"""End-to-end API tests. They need a MySQL database loaded with schema.sql and
add_movies.sql (see the README). Every test creates its own throwaway user."""
import os
import sys
import uuid
from types import SimpleNamespace

import dns.resolver
import pytest

os.environ.setdefault("DB_HOST", "127.0.0.1")
os.environ.setdefault("APP_ENV", "development")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app as backend  # noqa: E402

PASSWORD = "test-pass-123"


@pytest.fixture
def client():
    return backend.app.test_client()


class FakeDNS:
    """Stands in for real DNS, so the tests give the same result anywhere."""

    def resolve(self, domain, record):
        domain = str(domain).rstrip(".")
        if domain == "dns-down.com":
            raise dns.resolver.NoNameservers()
        if domain == "no-mail.com" and record == "MX":
            return [SimpleNamespace(preference=0, exchange=".")]  # "we do not accept email"
        if domain == "example.com" and record == "MX":
            return [SimpleNamespace(preference=10, exchange="mail.example.com.")]
        raise dns.resolver.NXDOMAIN()


@pytest.fixture(autouse=True)
def fake_dns(monkeypatch):
    monkeypatch.setattr(backend, "EMAIL_DNS", FakeDNS())


def sign_up(client, role="user"):
    email = f"{uuid.uuid4().hex[:12]}@example.com"
    res = client.post("/api/register", json={"name": "Tester", "email": email, "password": PASSWORD})
    assert res.status_code == 201
    if role == "admin":
        conn = backend.get_db()
        conn.cursor().execute("UPDATE users SET role='admin' WHERE email=%s", (email,))
        conn.commit()
        conn.close()
    res = client.post("/api/login", json={"email": email, "password": PASSWORD})
    assert res.status_code == 200, res.json
    res = client.post("/api/login/verify-otp", json={"email": email, "code": res.json["dev_otp"]})
    assert res.status_code == 200, res.json
    return email, {"Authorization": f"Bearer {res.json['token']}"}


@pytest.fixture
def movie_id(client):
    return client.get("/api/movies").json[0]["movie_id"]


def test_catalog_is_seeded(client):
    assert len(client.get("/api/movies").json) > 0


def test_register_login_and_wrong_password(client):
    email, headers = sign_up(client)
    assert client.get("/api/reviews/user", headers=headers).status_code == 200
    assert client.post("/api/login", json={"email": email, "password": "nope"}).status_code == 401


@pytest.mark.parametrize("domain,status", [
    ("this-domain-does-not-exist.com", 400),
    ("no-mail.com", 400),
    ("example.com", 201),
    ("dns-down.com", 201),
])
def test_sign_up_checks_the_email_domain(client, domain, status):
    body = {"name": "Tester", "email": f"{uuid.uuid4().hex[:12]}@{domain}", "password": PASSWORD}
    res = client.post("/api/register", json=body)
    assert res.status_code == status, res.json
    if status == 400:
        assert "domain" in res.json["message"]


def test_sign_up_rejects_short_passwords_and_long_emails(client):
    body = {"name": "Tester", "email": "short@example.com", "password": "123"}
    assert client.post("/api/register", json=body).status_code == 400
    body = {"name": "Tester", "email": "a" * 60 + "@example.com", "password": PASSWORD}
    assert client.post("/api/register", json=body).status_code == 400


def test_password_reset(client):
    email, _ = sign_up(client)
    code = client.post("/api/password-reset/request", json={"email": email}).json["dev_reset_code"]
    body = {"email": email, "code": code, "new_password": "another-pass-1"}
    assert client.post("/api/password-reset/confirm", json=body).status_code == 200
    assert client.post("/api/login", json={"email": email, "password": "another-pass-1"}).status_code == 200


def test_codes_are_never_returned_in_production(client, monkeypatch):
    email, _ = sign_up(client)
    monkeypatch.setattr(backend, "IS_DEV", False, raising=False)
    reset = client.post("/api/password-reset/request", json={"email": email})
    assert "dev_reset_code" not in reset.json
    unknown = client.post("/api/password-reset/request", json={"email": "nobody@example.com"})
    assert (reset.status_code, reset.json) == (unknown.status_code, unknown.json)
    assert "dev_otp" not in client.post("/api/login", json={"email": email, "password": PASSWORD}).json


def test_review_create_update_delete(client, movie_id):
    _, headers = sign_up(client)
    body = {"movie_id": movie_id, "rating": 4, "comment": "Good"}
    assert client.post("/api/reviews", json=body, headers=headers).status_code == 201
    assert client.post("/api/reviews", json={**body, "rating": 5}, headers=headers).status_code == 200
    assert client.get("/api/reviews/user", headers=headers).json[0]["rating"] == 5
    assert client.delete(f"/api/reviews/movie/{movie_id}", headers=headers).status_code == 200
    assert client.get("/api/reviews/user", headers=headers).json == []
    assert client.delete(f"/api/reviews/movie/{movie_id}", headers=headers).status_code == 404


def test_trust_heatmap(client, movie_id):
    _, headers = sign_up(client)
    client.post("/api/reviews", json={"movie_id": movie_id, "rating": 4}, headers=headers)
    res = client.get(f"/api/trust-heatmap/{movie_id}")
    assert res.status_code == 200
    assert res.json["review_count"] >= 1


def test_explain_algorithm(client, movie_id):
    _, headers = sign_up(client)
    client.post("/api/reviews", json={"movie_id": movie_id, "rating": 5}, headers=headers)
    res = client.get(f"/api/explain-algorithm/{movie_id}", headers=headers)
    assert res.status_code == 200
    assert 0 <= res.json["scores"]["overall_score"] <= 100


def test_recommendations_follow_preferences(client):
    _, headers = sign_up(client)
    prefs = {"favorite_genres": ["Animation"], "favorite_languages": ["English"], "favorite_moods": []}
    assert client.post("/api/onboarding/preferences", json=prefs, headers=headers).status_code == 200
    recs = client.get("/api/recommendations", headers=headers).json["recommendations"]
    assert any(movie["genre"] == "Animation" for movie in recs)


def test_admin_edit_keeps_untouched_fields(client):
    _, headers = sign_up(client, role="admin")
    movie = {"title": "Temp", "genre": "Drama", "language": "English", "release_year": 2020}
    assert client.post("/api/movies", json=movie, headers=headers).status_code == 201
    mid = client.get("/api/movies").json[0]["movie_id"]
    try:
        client.put(f"/api/movies/{mid}", json={"title": "Renamed"}, headers=headers)
        saved = client.get(f"/api/movies/{mid}").json
        assert (saved["title"], saved["genre"], saved["release_year"]) == ("Renamed", "Drama", 2020)
    finally:
        assert client.delete(f"/api/movies/{mid}", headers=headers).status_code == 200
    assert client.get("/api/admin/analytics", headers=headers).status_code == 200


def test_normal_users_cannot_edit_movies(client, movie_id):
    _, headers = sign_up(client)
    assert client.put(f"/api/movies/{movie_id}", json={"title": "x"}, headers=headers).status_code == 403


def test_decision_trace_is_recorded_for_the_signed_in_user_only(client, movie_id):
    _, headers = sign_up(client)
    body = {"movie_id": movie_id, "trace_path": ["Home", "Browse"], "decision_source": "browse"}
    assert client.post("/api/decision-trace", json=body, headers=headers).status_code == 201
    mine = client.get("/api/user/decision-traces", headers=headers).json
    assert mine["user_behavior"]["total_traces"] == 1
    victim = backend.jwt.decode(headers["Authorization"].split()[1], options={"verify_signature": False})
    client.post("/api/decision-trace", json={**body, "user_id": victim["user_id"]})
    assert client.get("/api/user/decision-traces", headers=headers).json["user_behavior"]["total_traces"] == 1
