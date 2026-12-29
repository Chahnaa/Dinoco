from flask import Flask, request, jsonify
from flask_cors import CORS
import mysql.connector
import os
import json
import re
from dotenv import load_dotenv
from werkzeug.security import generate_password_hash, check_password_hash
import logging
from datetime import datetime, timedelta
import secrets
import smtplib
import time
from email.message import EmailMessage
from functools import wraps
import jwt
from email_validator import EmailNotValidError, caching_resolver, validate_email

load_dotenv()

# Configure logging
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()
logger = logging.getLogger("movie-review-backend")
handler = logging.StreamHandler()
formatter = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
handler.setFormatter(formatter)
logger.addHandler(handler)
logger.setLevel(LOG_LEVEL)

DB_CONFIG = {
    "host": os.getenv("DB_HOST", "db"),
    "user": os.getenv("DB_USER", "movieuser"),
    "password": os.getenv("DB_PASSWORD", "StrongPassword!"),
    "database": os.getenv("DB_NAME", "movie_review_db"),
}

# In development the API returns one-time codes in its responses, so the app can
# be used without an email server. Never set this on a public deployment.
IS_DEV = os.getenv("APP_ENV", "production").lower() == "development"

SECRET_KEY = os.getenv("SECRET_KEY") or ("local-development-only-secret-key-0000" if IS_DEV else None)
if not SECRET_KEY:
    raise RuntimeError("Set SECRET_KEY, or APP_ENV=development when running locally.")

app = Flask(__name__)
app.config['SECRET_KEY'] = SECRET_KEY
CORS(app)

MOOD_GENRE_MAP = {
    "adventurous": {"Adventure", "Action", "Sci-Fi", "Fantasy"},
    "thought-provoking": {"Sci-Fi", "Mystery", "Biography"},
    "emotional": {"Drama", "Romance", "Family"},
    "feel-good": {"Comedy", "Animation", "Musical", "Family"},
    "intense": {"Thriller", "Crime", "Horror", "Action"},
    "inspiring": {"Biography", "Sport", "Documentary", "Drama"},
}

EMAIL_PATTERN = re.compile(
    r"^[A-Za-z0-9._%+-]+@(?!(?:\d+\.)+\d+$)(?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,}$"
)


def is_valid_email(email):
    return bool(email and EMAIL_PATTERN.fullmatch(str(email).strip()))


EMAIL_DNS = caching_resolver(timeout=5)


def can_receive_email(email):
    """Look up the domain in DNS: it must exist and accept email.

    If DNS itself is unreachable the address is allowed, so an outage does not
    block sign-ups. The login code still proves who owns the mailbox.
    """
    try:
        validate_email(email, check_deliverability=True, dns_resolver=EMAIL_DNS)
        return True
    except EmailNotValidError as e:
        logger.info("Rejected sign-up email: %s", e)
        return False


def create_jwt_token(user_id, email, role):
    """Create a JWT token for authenticated users."""
    payload = {
        'user_id': user_id,
        'email': email,
        'role': role,
        'exp': datetime.utcnow() + timedelta(days=7)
    }
    return jwt.encode(payload, app.config['SECRET_KEY'], algorithm='HS256')

def verify_jwt_token(token):
    """Verify JWT token and return payload if valid."""
    try:
        payload = jwt.decode(token, app.config['SECRET_KEY'], algorithms=['HS256'])
        return payload
    except jwt.ExpiredSignatureError:
        return None
    except jwt.InvalidTokenError:
        return None

def require_auth(f):
    """Decorator to require authentication."""
    @wraps(f)
    def decorated(*args, **kwargs):
        token = None
        auth_header = request.headers.get('Authorization')
        if auth_header:
            try:
                token = auth_header.split(' ')[1]
            except IndexError:
                return jsonify({'message': 'Invalid token format'}), 401
        
        if not token:
            return jsonify({'message': 'Token required'}), 401
        
        payload = verify_jwt_token(token)
        if not payload:
            return jsonify({'message': 'Invalid or expired token'}), 401
        
        request.user = payload
        return f(*args, **kwargs)
    return decorated

def require_role(*roles):
    """Decorator to require specific roles."""
    def decorator(f):
        @wraps(f)
        @require_auth
        def decorated(*args, **kwargs):
            if request.user.get('role') not in roles:
                return jsonify({'message': 'Insufficient permissions'}), 403
            return f(*args, **kwargs)
        return decorated
    return decorator


def ensure_movie_schema():
    conn = None
    try:
        conn = get_db()
        cursor = conn.cursor()

        required_columns = {
            "duration_minutes": "INT",
            "poster_url": "VARCHAR(255)",
            "description": "TEXT",
        }

        for column_name, column_definition in required_columns.items():
            cursor.execute(
                """
                SELECT COUNT(*)
                FROM INFORMATION_SCHEMA.COLUMNS
                WHERE TABLE_SCHEMA = %s
                  AND TABLE_NAME = 'movies'
                  AND COLUMN_NAME = %s
                """,
                (DB_CONFIG["database"], column_name),
            )
            column_exists = cursor.fetchone()[0] > 0
            if not column_exists:
                cursor.execute(
                    f"ALTER TABLE movies ADD COLUMN {column_name} {column_definition}"
                )

        conn.commit()
    except mysql.connector.Error:
        logger.exception("Failed to migrate movies schema")
    finally:
        if conn:
            conn.close()


def ensure_auth_schema():
    conn = None
    try:
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS login_otps (
                otp_id INT AUTO_INCREMENT PRIMARY KEY,
                user_id INT NOT NULL,
                code_hash VARCHAR(255) NOT NULL,
                expires_at DATETIME NOT NULL,
                consumed TINYINT(1) DEFAULT 0,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                INDEX (user_id),
                INDEX (expires_at)
            )
            """
        )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS password_reset_otps (
                reset_id INT AUTO_INCREMENT PRIMARY KEY,
                user_id INT NOT NULL,
                code_hash VARCHAR(255) NOT NULL,
                expires_at DATETIME NOT NULL,
                consumed TINYINT(1) DEFAULT 0,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                INDEX (user_id),
                INDEX (expires_at),
                FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
            )
            """
        )
        conn.commit()
    except mysql.connector.Error:
        logger.exception("Failed to migrate auth schema")
    finally:
        if conn:
            conn.close()

def ensure_decision_trace_schema():
    conn = None
    try:
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS decision_traces (
                trace_id INT AUTO_INCREMENT PRIMARY KEY,
                user_id INT,
                movie_id INT NOT NULL,
                trace_path JSON NOT NULL,
                trace_summary VARCHAR(255),
                decision_source ENUM('search', 'filter', 'trending', 'recommendation', 'browse', 'direct') DEFAULT 'browse',
                num_steps INT,
                time_spent_seconds INT,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                INDEX (user_id),
                INDEX (movie_id),
                INDEX (decision_source),
                INDEX (created_at),
                FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE SET NULL,
                FOREIGN KEY (movie_id) REFERENCES movies(movie_id) ON DELETE CASCADE
            )
            """
        )
        conn.commit()
    except mysql.connector.Error:
        logger.exception("Failed to migrate decision_traces schema")
    finally:
        if conn:
            conn.close()

def ensure_user_preferences_schema():
    conn = None
    try:
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS user_preferences (
                user_id INT PRIMARY KEY,
                favorite_genres JSON,
                favorite_languages JSON,
                favorite_moods JSON,
                onboarding_completed TINYINT(1) DEFAULT 0,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
            )
            """
        )
        conn.commit()
    except mysql.connector.Error:
        logger.exception("Failed to migrate user_preferences schema")
    finally:
        if conn:
            conn.close()

def parse_json_array(value):
    if not value:
        return []
    if isinstance(value, list):
        return value
    try:
        parsed = json.loads(value)
        return parsed if isinstance(parsed, list) else []
    except (TypeError, json.JSONDecodeError):
        return []

def load_user_preferences(cursor, user_id):
    cursor.execute(
        """
        SELECT favorite_genres, favorite_languages, favorite_moods, onboarding_completed, updated_at
        FROM user_preferences
        WHERE user_id = %s
        """,
        (user_id,),
    )
    row = cursor.fetchone()
    if not row:
        return {
            "favorite_genres": [],
            "favorite_languages": [],
            "favorite_moods": [],
            "onboarding_completed": False,
            "updated_at": None,
        }
    return {
        "favorite_genres": parse_json_array(row.get("favorite_genres")),
        "favorite_languages": parse_json_array(row.get("favorite_languages")),
        "favorite_moods": parse_json_array(row.get("favorite_moods")),
        "onboarding_completed": bool(row.get("onboarding_completed")),
        "updated_at": row.get("updated_at"),
    }

def build_taste_summary(preferences, insights):
    genres = preferences["favorite_genres"] or insights["top_genres"]
    languages = preferences["favorite_languages"] or insights["top_languages"]
    moods = preferences["favorite_moods"] or insights["dominant_moods"]

    parts = []
    if moods:
        parts.append(", ".join(moods[:2]))
    if genres:
        parts.append("/".join(genres[:2]))
    if languages:
        parts.append(f"{languages[0]} cinema")

    if not parts:
        return "Build your taste profile to unlock smarter recommendations."

    return "You lean toward " + " with ".join(parts) + "."

def build_taste_profile(cursor, user_id):
    preferences = load_user_preferences(cursor, user_id)

    cursor.execute(
        """
        SELECT m.genre, AVG(r.rating) AS avg_rating, COUNT(*) AS review_count
        FROM reviews r
        JOIN movies m ON r.movie_id = m.movie_id
        WHERE r.user_id = %s AND m.genre IS NOT NULL
        GROUP BY m.genre
        ORDER BY AVG(r.rating) DESC, COUNT(*) DESC
        LIMIT 5
        """,
        (user_id,),
    )
    genre_rows = cursor.fetchall()

    cursor.execute(
        """
        SELECT m.language, AVG(r.rating) AS avg_rating, COUNT(*) AS review_count
        FROM reviews r
        JOIN movies m ON r.movie_id = m.movie_id
        WHERE r.user_id = %s AND m.language IS NOT NULL
        GROUP BY m.language
        ORDER BY AVG(r.rating) DESC, COUNT(*) DESC
        LIMIT 5
        """,
        (user_id,),
    )
    language_rows = cursor.fetchall()

    top_genres = [row["genre"] for row in genre_rows if row.get("genre")]
    top_languages = [row["language"] for row in language_rows if row.get("language")]

    dominant_moods = []
    seed_genres = preferences["favorite_genres"] or top_genres
    for mood, mapped_genres in MOOD_GENRE_MAP.items():
        if any(genre in mapped_genres for genre in seed_genres):
            dominant_moods.append(mood)

    insights = {
        "top_genres": top_genres[:3],
        "top_languages": top_languages[:3],
        "dominant_moods": (preferences["favorite_moods"] or dominant_moods)[:3],
        "review_count": sum(int(row.get("review_count") or 0) for row in genre_rows),
    }

    return {
        "preferences": preferences,
        "insights": insights,
        "summary": build_taste_summary(preferences, insights),
    }

def get_db():
    try:
        conn = mysql.connector.connect(**DB_CONFIG)
        return conn
    except mysql.connector.Error as e:
        logger.exception("Failed to get DB connection")
        raise


def wait_for_db():
    """MySQL can take a while to accept connections when started alongside the API."""
    deadline = time.monotonic() + int(os.getenv("DB_WAIT_SECONDS", "30"))
    while True:
        try:
            mysql.connector.connect(**DB_CONFIG).close()
            return
        except mysql.connector.Error as e:
            if time.monotonic() >= deadline:
                logger.error("Database is not reachable: %s", e)
                return
            time.sleep(2)


wait_for_db()
ensure_movie_schema()
ensure_auth_schema()
ensure_decision_trace_schema()
ensure_user_preferences_schema()


def send_otp_email(to_email, code):
    smtp_host = os.getenv("SMTP_HOST")
    smtp_port = int(os.getenv("SMTP_PORT", "587"))
    smtp_user = os.getenv("SMTP_USER")
    smtp_pass = os.getenv("SMTP_PASS")
    smtp_from = os.getenv("SMTP_FROM", smtp_user or "no-reply@dinoco.local")
    use_tls = os.getenv("SMTP_USE_TLS", "true").lower() == "true"

    if not smtp_host or not smtp_user or not smtp_pass:
        logger.warning("SMTP not configured, login code was not emailed")
        if IS_DEV:
            logger.warning("Development login code for %s: %s", to_email, code)
        return False

    msg = EmailMessage()
    msg["Subject"] = "Dinoco login verification code"
    msg["From"] = smtp_from
    msg["To"] = to_email
    msg.set_content(
        f"Your Dinoco verification code is {code}. It expires in 10 minutes."
    )

    try:
        with smtplib.SMTP(smtp_host, smtp_port) as server:
            if use_tls:
                server.starttls()
            server.login(smtp_user, smtp_pass)
            server.send_message(msg)
        logger.info("Email sent successfully to %s", to_email)
        return True
    except Exception as e:
        logger.error("Failed to send email to %s: %s", to_email, str(e))
        return False

def send_password_reset_email(to_email, code):
    smtp_host = os.getenv("SMTP_HOST")
    smtp_port = int(os.getenv("SMTP_PORT", "587"))
    smtp_user = os.getenv("SMTP_USER")
    smtp_pass = os.getenv("SMTP_PASS")
    smtp_from = os.getenv("SMTP_FROM", smtp_user or "no-reply@dinoco.local")
    use_tls = os.getenv("SMTP_USE_TLS", "true").lower() == "true"

    if not smtp_host or not smtp_user or not smtp_pass:
        logger.warning("SMTP not configured, reset code was not emailed")
        if IS_DEV:
            logger.warning("Development reset code for %s: %s", to_email, code)
        return False

    msg = EmailMessage()
    msg["Subject"] = "Dinoco password reset code"
    msg["From"] = smtp_from
    msg["To"] = to_email
    msg.set_content(
        f"Your Dinoco password reset code is {code}. It expires in 10 minutes."
    )

    try:
        with smtplib.SMTP(smtp_host, smtp_port) as server:
            if use_tls:
                server.starttls()
            server.login(smtp_user, smtp_pass)
            server.send_message(msg)
        logger.info("Password reset email sent successfully to %s", to_email)
        return True
    except Exception as e:
        logger.error("Failed to send password reset email to %s: %s", to_email, str(e))
        return False

def issue_login_otp(user_id, email):
    code = f"{secrets.randbelow(1000000):06d}"
    code_hash = generate_password_hash(code)
    expires_at = datetime.utcnow() + timedelta(minutes=10)
    conn = None
    try:
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute(
            "UPDATE login_otps SET consumed=1 WHERE user_id=%s",
            (user_id,),
        )
        cursor.execute(
            "INSERT INTO login_otps (user_id, code_hash, expires_at) VALUES (%s,%s,%s)",
            (user_id, code_hash, expires_at),
        )
        conn.commit()
    finally:
        if conn:
            conn.close()

    smtp_sent = send_otp_email(email, code)
    return code if not smtp_sent else None

def issue_password_reset_otp(user_id, email):
    code = f"{secrets.randbelow(1000000):06d}"
    code_hash = generate_password_hash(code)
    expires_at = datetime.utcnow() + timedelta(minutes=10)
    conn = None
    try:
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute(
            "UPDATE password_reset_otps SET consumed=1 WHERE user_id=%s",
            (user_id,),
        )
        cursor.execute(
            "INSERT INTO password_reset_otps (user_id, code_hash, expires_at) VALUES (%s,%s,%s)",
            (user_id, code_hash, expires_at),
        )
        conn.commit()
    finally:
        if conn:
            conn.close()

    smtp_sent = send_password_reset_email(email, code)
    return code if not smtp_sent else None


@app.route("/")
def home():
    return "Movie Review Backend Running!"


@app.route("/api/register", methods=["POST"])
def register():
    data = request.json or {}
    name = str(data.get("name") or "").strip()
    email = str(data.get("email") or "").strip().lower()
    password = str(data.get("password") or "")
    if not name or not email or not password:
        return jsonify({"message": "name, email and password required"}), 400
    if len(name) > 50 or len(email) > 50:
        return jsonify({"message": "Name and email must be 50 characters or fewer"}), 400
    if len(password) < 6:
        return jsonify({"message": "Password must be at least 6 characters"}), 400
    if not is_valid_email(email):
        return jsonify({"message": "Enter a valid email address"}), 400
    if not can_receive_email(email):
        return jsonify({"message": "This email domain does not exist or cannot receive email. Check the part after @."}), 400

    hashed = generate_password_hash(password)
    conn = None
    try:
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO users (name, email, password) VALUES (%s,%s,%s)",
            (name, email, hashed),
        )
        conn.commit()
        return jsonify({"message": "User registered successfully!"}), 201
    except mysql.connector.IntegrityError:
        logger.info("Attempt to register existing email: %s", email)
        return jsonify({"message": "Email already registered"}), 400
    except mysql.connector.Error:
        logger.exception("Database error during register")
        return jsonify({"message": "Internal server error"}), 500
    finally:
        if conn:
            conn.close()


@app.route("/api/login", methods=["POST"])
def login():
    data = request.json or {}
    email = data.get("email")
    password = data.get("password")
    if not email or not password:
        return jsonify({"message": "email and password required"}), 400
    if not is_valid_email(email):
        return jsonify({"message": "Enter a valid email address"}), 400

    conn = None
    try:
        conn = get_db()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT * FROM users WHERE email=%s", (email,))
        user = cursor.fetchone()
        if user and check_password_hash(user["password"], password):
            dev_code = issue_login_otp(user["user_id"], user["email"])
            payload = {
                "message": "OTP sent",
                "otp_required": True,
                "email": user["email"],
            }
            if dev_code and IS_DEV:
                payload["dev_otp"] = dev_code
            elif dev_code:
                return jsonify({"message": "Could not send the login email. Please try again later."}), 503
            return jsonify(payload)
        return jsonify({"message": "Invalid credentials"}), 401
    except mysql.connector.Error:
        logger.exception("Database error during login for %s", email)
        return jsonify({"message": "Internal server error"}), 500
    finally:
        if conn:
            conn.close()


@app.route("/api/login/verify-otp", methods=["POST"])
def verify_login_otp():
    data = request.json or {}
    email = data.get("email")
    code = data.get("code")
    if not email or not code:
        return jsonify({"message": "email and code required"}), 400
    if not is_valid_email(email):
        return jsonify({"message": "Enter a valid email address"}), 400

    conn = None
    try:
        conn = get_db()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT * FROM users WHERE email=%s", (email,))
        user = cursor.fetchone()
        if not user:
            return jsonify({"message": "Invalid credentials"}), 401

        cursor.execute(
            """
            SELECT * FROM login_otps
            WHERE user_id=%s AND consumed=0 AND expires_at > %s
            ORDER BY created_at DESC LIMIT 1
            """,
            (user["user_id"], datetime.utcnow()),
        )
        otp = cursor.fetchone()
        if not otp or not check_password_hash(otp["code_hash"], code):
            return jsonify({"message": "Invalid or expired code"}), 401

        cursor.execute("UPDATE login_otps SET consumed=1 WHERE otp_id=%s", (otp["otp_id"],))
        conn.commit()

        # Create JWT token
        token = create_jwt_token(user["user_id"], user["email"], user["role"])
        user.pop("password", None)
        return jsonify({"message": "Login successful", "user": user, "token": token})
    except mysql.connector.Error:
        logger.exception("Database error during OTP verify for %s", email)
        return jsonify({"message": "Internal server error"}), 500
    finally:
        if conn:
            conn.close()


@app.route("/api/password-reset/request", methods=["POST"])
def request_password_reset():
    data = request.json or {}
    email = data.get("email")
    if not email:
        return jsonify({"message": "email required"}), 400
    if not is_valid_email(email):
        return jsonify({"message": "Enter a valid email address"}), 400

    conn = None
    try:
        conn = get_db()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT user_id, email FROM users WHERE email=%s", (email,))
        user = cursor.fetchone()

        if user:
            dev_code = issue_password_reset_otp(user["user_id"], user["email"])
            payload = {"message": "If that email exists, a reset code has been sent."}
            if dev_code and IS_DEV:
                payload["dev_reset_code"] = dev_code
            return jsonify(payload), 200

        return jsonify({"message": "If that email exists, a reset code has been sent."}), 200
    except mysql.connector.Error:
        logger.exception("Database error during password reset request for %s", email)
        return jsonify({"message": "Internal server error"}), 500
    finally:
        if conn:
            conn.close()


@app.route("/api/password-reset/confirm", methods=["POST"])
def confirm_password_reset():
    data = request.json or {}
    email = data.get("email")
    code = data.get("code")
    new_password = data.get("new_password")

    if not email or not code or not new_password:
        return jsonify({"message": "email, code and new_password required"}), 400
    if not is_valid_email(email):
        return jsonify({"message": "Enter a valid email address"}), 400

    if len(str(new_password)) < 6:
        return jsonify({"message": "Password must be at least 6 characters"}), 400

    conn = None
    try:
        conn = get_db()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT * FROM users WHERE email=%s", (email,))
        user = cursor.fetchone()
        if not user:
            return jsonify({"message": "Invalid or expired reset code"}), 401

        cursor.execute(
            """
            SELECT * FROM password_reset_otps
            WHERE user_id=%s AND consumed=0 AND expires_at > %s
            ORDER BY created_at DESC LIMIT 1
            """,
            (user["user_id"], datetime.utcnow()),
        )
        reset_otp = cursor.fetchone()
        if not reset_otp or not check_password_hash(reset_otp["code_hash"], code):
            return jsonify({"message": "Invalid or expired reset code"}), 401

        hashed = generate_password_hash(new_password)
        cursor.execute("UPDATE users SET password=%s WHERE user_id=%s", (hashed, user["user_id"]))
        cursor.execute("UPDATE password_reset_otps SET consumed=1 WHERE reset_id=%s", (reset_otp["reset_id"],))
        cursor.execute("UPDATE login_otps SET consumed=1 WHERE user_id=%s", (user["user_id"],))
        conn.commit()

        return jsonify({"message": "Password updated successfully. Please sign in."}), 200
    except mysql.connector.Error:
        logger.exception("Database error during password reset confirm for %s", email)
        return jsonify({"message": "Internal server error"}), 500
    finally:
        if conn:
            conn.close()


@app.route("/api/movies", methods=["GET"])
def get_movies():
    conn = None
    try:
        conn = get_db()
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT m.*, COALESCE(AVG(r.rating), 0) AS avg_rating,
                   COUNT(r.review_id) AS review_count
            FROM movies m
            LEFT JOIN reviews r ON m.movie_id = r.movie_id
            GROUP BY m.movie_id
            ORDER BY m.movie_id DESC
            """
        )
        movies = cursor.fetchall()
        return jsonify(movies)
    except mysql.connector.Error:
        logger.exception("Failed to fetch movies")
        return jsonify({"message": "Internal server error"}), 500
    finally:
        if conn:
            conn.close()


@app.route("/api/movies/<int:id>", methods=["GET"])
def get_movie(id):
    conn = None
    try:
        conn = get_db()
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT m.*, COALESCE(AVG(r.rating), 0) AS avg_rating,
                   COUNT(r.review_id) AS review_count
            FROM movies m
            LEFT JOIN reviews r ON m.movie_id = r.movie_id
            WHERE m.movie_id=%s
            GROUP BY m.movie_id
            """,
            (id,),
        )
        movie = cursor.fetchone()
        if not movie:
            return jsonify({"message": "Movie not found"}), 404
        return jsonify(movie)
    except mysql.connector.Error:
        logger.exception("Failed to fetch movie id=%s", id)
        return jsonify({"message": "Internal server error"}), 500
    finally:
        if conn:
            conn.close()


@app.route("/api/movies", methods=["POST"])
@require_auth
@require_role('admin')
def add_movie():
    data = request.json or {}
    title = data.get("title")
    if not title:
        return jsonify({"message": "title required"}), 400
    conn = None
    try:
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT INTO movies (title, genre, language, release_year, duration_minutes, poster_url, description)
            VALUES (%s,%s,%s,%s,%s,%s,%s)
            """,
            (
                data.get("title"),
                data.get("genre"),
                data.get("language"),
                data.get("release_year"),
                data.get("duration_minutes"),
                data.get("poster_url"),
                data.get("description"),
            ),
        )
        conn.commit()
        return jsonify({"message": "Movie added successfully"}), 201
    except mysql.connector.Error:
        logger.exception("Failed to add movie: %s", data)
        return jsonify({"message": "Internal server error"}), 500
    finally:
        if conn:
            conn.close()


@app.route("/api/movies/<int:id>", methods=["PUT"])
@require_auth
@require_role('admin')
def update_movie(id):
    data = request.json or {}
    # Only change the fields that were sent, so a partial edit keeps the rest.
    editable = ("title", "genre", "language", "release_year", "duration_minutes", "poster_url", "description")
    fields = [field for field in editable if field in data]
    if not fields:
        return jsonify({"message": "No fields to update"}), 400
    if "title" in fields and not str(data["title"] or "").strip():
        return jsonify({"message": "title required"}), 400
    conn = None
    try:
        conn = get_db()
        cursor = conn.cursor()
        assignments = ", ".join(f"{field}=%s" for field in fields)
        cursor.execute(
            f"UPDATE movies SET {assignments} WHERE movie_id=%s",
            [data[field] for field in fields] + [id],
        )
        conn.commit()
        return jsonify({"message": "Movie updated successfully"})
    except mysql.connector.Error:
        logger.exception("Failed to update movie id=%s", id)
        return jsonify({"message": "Internal server error"}), 500
    finally:
        if conn:
            conn.close()


@app.route("/api/movies/<int:id>", methods=["DELETE"])
@require_auth
@require_role('admin')
def delete_movie(id):
    conn = None
    try:
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute("DELETE FROM movies WHERE movie_id=%s", (id,))
        conn.commit()
        return jsonify({"message": "Movie deleted successfully"})
    except mysql.connector.Error:
        logger.exception("Failed to delete movie id=%s", id)
        return jsonify({"message": "Internal server error"}), 500
    finally:
        if conn:
            conn.close()


@app.route("/api/reviews", methods=["POST"])
@require_auth
def add_review():
    """Create or update a review. One review per user per movie."""
    data = request.json or {}
    user_id = request.user.get("user_id")
    movie_id = data.get("movie_id")
    rating = data.get("rating")
    comment = data.get("comment", "")
    
    if not all([user_id, movie_id, rating]):
        return jsonify({"message": "user_id, movie_id, and rating required"}), 400
    
    try:
        rating = int(rating)
        if rating < 1 or rating > 5:
            return jsonify({"message": "rating must be between 1 and 5"}), 400
    except (ValueError, TypeError):
        return jsonify({"message": "rating must be a number"}), 400
    
    conn = None
    try:
        conn = get_db()
        cursor = conn.cursor(dictionary=True)
        
        # Check if movie exists
        cursor.execute("SELECT movie_id FROM movies WHERE movie_id=%s", (movie_id,))
        if not cursor.fetchone():
            return jsonify({"message": "Movie not found"}), 404
        
        # Check if user already reviewed this movie
        cursor.execute(
            "SELECT review_id FROM reviews WHERE user_id=%s AND movie_id=%s",
            (user_id, movie_id)
        )
        existing_review = cursor.fetchone()
        
        if existing_review:
            # Update existing review
            cursor.execute(
                "UPDATE reviews SET rating=%s, comment=%s, review_date=NOW() WHERE user_id=%s AND movie_id=%s",
                (rating, comment, user_id, movie_id)
            )
        else:
            # Create new review
            cursor.execute(
                "INSERT INTO reviews (user_id, movie_id, rating, comment) VALUES (%s,%s,%s,%s)",
                (user_id, movie_id, rating, comment)
            )
        
        conn.commit()
        
        return jsonify({
            "message": "Review updated successfully" if existing_review else "Review added successfully",
            "user_id": user_id,
            "movie_id": movie_id,
            "rating": rating
        }), 200 if existing_review else 201
        
    except mysql.connector.Error as e:
        logger.exception("Failed to add/update review: %s", str(e))
        return jsonify({"message": "Internal server error"}), 500
    finally:
        if conn:
            conn.close()


@app.route("/api/reviews/movie/<int:movie_id>", methods=["DELETE"])
@require_auth
def delete_own_review(movie_id):
    """Delete the signed-in user's review of a movie."""
    conn = None
    try:
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute(
            "DELETE FROM reviews WHERE movie_id=%s AND user_id=%s",
            (movie_id, request.user.get("user_id")),
        )
        conn.commit()
        if cursor.rowcount == 0:
            return jsonify({"message": "Review not found"}), 404
        return jsonify({"message": "Review deleted successfully"})
    except mysql.connector.Error:
        logger.exception("Failed to delete review for movie_id=%s", movie_id)
        return jsonify({"message": "Internal server error"}), 500
    finally:
        if conn:
            conn.close()


@app.route("/api/stats", methods=["GET"])
def get_stats():
    conn = None
    try:
        conn = get_db()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT COUNT(*) AS total_movies FROM movies")
        total_movies = cursor.fetchone()["total_movies"]
        cursor.execute("SELECT COUNT(*) AS total_users FROM users")
        total_users = cursor.fetchone()["total_users"]
        cursor.execute("SELECT COUNT(*) AS total_reviews FROM reviews")
        total_reviews = cursor.fetchone()["total_reviews"]
        return jsonify(
            {
                "total_movies": total_movies,
                "total_users": total_users,
                "total_reviews": total_reviews,
            }
        )
    except mysql.connector.Error:
        logger.exception("Failed to fetch stats")
        return jsonify({"message": "Internal server error"}), 500
    finally:
        if conn:
            conn.close()


@app.route("/api/admin/analytics", methods=["GET"])
@require_auth
@require_role('admin')
def get_admin_analytics():
    """Get comprehensive admin analytics data."""
    conn = None
    try:
        conn = get_db()
        cursor = conn.cursor(dictionary=True)
        
        # Top 5 most reviewed movies
        cursor.execute("""
            SELECT m.movie_id, m.title, m.poster_url, 
                   COUNT(r.review_id) as review_count,
                   COALESCE(AVG(r.rating), 0) as avg_rating
            FROM movies m
            LEFT JOIN reviews r ON m.movie_id = r.movie_id
            GROUP BY m.movie_id, m.title, m.poster_url
            ORDER BY review_count DESC
            LIMIT 5
        """)
        top_reviewed_movies = cursor.fetchall()
        
        # Top 5 highest rated movies (minimum 3 reviews)
        cursor.execute("""
            SELECT m.movie_id, m.title, m.poster_url,
                   COUNT(r.review_id) as review_count,
                   AVG(r.rating) as avg_rating
            FROM movies m
            INNER JOIN reviews r ON m.movie_id = r.movie_id
            GROUP BY m.movie_id, m.title, m.poster_url
            HAVING COUNT(r.review_id) >= 3
            ORDER BY avg_rating DESC
            LIMIT 5
        """)
        top_rated_movies = cursor.fetchall()
        
        # Recent reviews (last 10)
        cursor.execute("""
            SELECT r.review_id, r.rating, r.comment, r.review_date,
                   u.name as user_name, m.title as movie_title
            FROM reviews r
            JOIN users u ON r.user_id = u.user_id
            JOIN movies m ON r.movie_id = m.movie_id
            ORDER BY r.review_date DESC
            LIMIT 10
        """)
        recent_reviews = cursor.fetchall()
        
        # User activity stats
        cursor.execute("""
            SELECT COUNT(DISTINCT user_id) as active_reviewers
            FROM reviews
            WHERE review_date >= DATE_SUB(NOW(), INTERVAL 30 DAY)
        """)
        active_reviewers = cursor.fetchone()["active_reviewers"]
        
        # Rating distribution
        cursor.execute("""
            SELECT rating, COUNT(*) as count
            FROM reviews
            GROUP BY rating
            ORDER BY rating DESC
        """)
        rating_distribution = cursor.fetchall()
        
        # Movies without reviews
        cursor.execute("""
            SELECT COUNT(*) as movies_without_reviews
            FROM movies m
            LEFT JOIN reviews r ON m.movie_id = r.movie_id
            WHERE r.review_id IS NULL
        """)
        movies_without_reviews = cursor.fetchone()["movies_without_reviews"]
        
        # Total stats
        cursor.execute("SELECT COUNT(*) AS total_movies FROM movies")
        total_movies = cursor.fetchone()["total_movies"]
        cursor.execute("SELECT COUNT(*) AS total_users FROM users")
        total_users = cursor.fetchone()["total_users"]
        cursor.execute("SELECT COUNT(*) AS total_reviews FROM reviews")
        total_reviews = cursor.fetchone()["total_reviews"]
        
        return jsonify({
            "overview": {
                "total_movies": total_movies,
                "total_users": total_users,
                "total_reviews": total_reviews,
                "active_reviewers_30d": active_reviewers,
                "movies_without_reviews": movies_without_reviews
            },
            "top_reviewed_movies": top_reviewed_movies,
            "top_rated_movies": top_rated_movies,
            "recent_reviews": recent_reviews,
            "rating_distribution": rating_distribution
        })
        
    except mysql.connector.Error as e:
        logger.exception("Failed to fetch admin analytics")
        return jsonify({"message": "Internal server error"}), 500
    finally:
        if conn:
            conn.close()


@app.route("/api/reviews/movie/<int:movie_id>", methods=["GET"])
def get_movie_reviews(movie_id):
    conn = None
    try:
        conn = get_db()
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            "SELECT r.*, u.name FROM reviews r JOIN users u ON r.user_id=u.user_id WHERE movie_id=%s ORDER BY r.review_date DESC",
            (movie_id,),
        )
        reviews = cursor.fetchall()
        return jsonify(reviews)
    except mysql.connector.Error:
        logger.exception("Failed to fetch reviews for movie_id=%s", movie_id)
        return jsonify({"message": "Internal server error"}), 500
    finally:
        if conn:
            conn.close()


@app.route("/api/reviews/movie/<int:movie_id>/user/<int:user_id>", methods=["GET"])
def get_user_review_for_movie(movie_id, user_id):
    """Get a specific user's review for a movie."""
    conn = None
    try:
        conn = get_db()
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            "SELECT * FROM reviews WHERE movie_id=%s AND user_id=%s",
            (movie_id, user_id)
        )
        review = cursor.fetchone()
        return jsonify(review) if review else jsonify({"message": "Review not found"}), (200 if review else 404)
    except mysql.connector.Error:
        logger.exception("Failed to fetch review for movie_id=%s, user_id=%s", movie_id, user_id)
        return jsonify({"message": "Internal server error"}), 500
    finally:
        if conn:
            conn.close()


@app.route("/api/reviews/movie/<int:movie_id>/stats", methods=["GET"])
def get_movie_rating_stats(movie_id):
    """Get aggregated rating statistics for a movie."""
    conn = None
    try:
        conn = get_db()
        cursor = conn.cursor(dictionary=True)
        
        # Get average rating and review count
        cursor.execute(
            """
            SELECT 
                COUNT(*) as review_count,
                AVG(rating) as avg_rating,
                MIN(rating) as min_rating,
                MAX(rating) as max_rating,
                ROUND(AVG(rating), 1) as avg_rating_rounded
            FROM reviews 
            WHERE movie_id=%s
            """,
            (movie_id,)
        )
        stats = cursor.fetchone()
        
        # Return proper response even if no reviews
        return jsonify({
            "review_count": stats["review_count"] or 0,
            "avg_rating": float(stats["avg_rating"]) if stats["avg_rating"] else 0,
            "avg_rating_rounded": float(stats["avg_rating_rounded"]) if stats["avg_rating_rounded"] else 0,
            "min_rating": stats["min_rating"],
            "max_rating": stats["max_rating"]
        })
    except mysql.connector.Error as err:
        logger.exception("Failed to fetch rating stats for movie_id=%s", movie_id)
        return jsonify({"message": "Internal server error"}), 500
    finally:
        if conn:
            conn.close()


@app.route("/api/reviews/user", methods=["GET"])
@require_auth
def get_user_reviews():
    """Get all reviews by the authenticated user."""
    user_id = request.user.get("user_id")
    conn = None
    try:
        conn = get_db()
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            "SELECT r.*, m.title FROM reviews r JOIN movies m ON r.movie_id=m.movie_id WHERE r.user_id=%s ORDER BY r.review_date DESC",
            (user_id,)
        )
        reviews = cursor.fetchall()
        return jsonify(reviews)
    except mysql.connector.Error:
        logger.exception("Failed to fetch reviews for user_id=%s", user_id)
        return jsonify({"message": "Internal server error"}), 500
    finally:
        if conn:
            conn.close()


@app.route("/api/onboarding/preferences", methods=["GET"])
@require_auth
def get_onboarding_preferences():
    user_id = request.user.get("user_id")
    conn = None
    try:
        conn = get_db()
        cursor = conn.cursor(dictionary=True)
        return jsonify(load_user_preferences(cursor, user_id))
    except mysql.connector.Error:
        logger.exception("Failed to fetch onboarding preferences for user_id=%s", user_id)
        return jsonify({"message": "Internal server error"}), 500
    finally:
        if conn:
            conn.close()


@app.route("/api/onboarding/preferences", methods=["POST"])
@require_auth
def save_onboarding_preferences():
    user_id = request.user.get("user_id")
    data = request.json or {}
    favorite_genres = data.get("favorite_genres") or []
    favorite_languages = data.get("favorite_languages") or []
    favorite_moods = data.get("favorite_moods") or []

    if not isinstance(favorite_genres, list) or not isinstance(favorite_languages, list) or not isinstance(favorite_moods, list):
        return jsonify({"message": "Preferences must be arrays"}), 400

    favorite_genres = [str(item).strip() for item in favorite_genres if str(item).strip()][:5]
    favorite_languages = [str(item).strip() for item in favorite_languages if str(item).strip()][:5]
    favorite_moods = [str(item).strip().lower() for item in favorite_moods if str(item).strip()][:5]
    onboarding_completed = bool(favorite_genres or favorite_languages or favorite_moods)

    conn = None
    try:
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT INTO user_preferences (user_id, favorite_genres, favorite_languages, favorite_moods, onboarding_completed)
            VALUES (%s, %s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE
                favorite_genres = VALUES(favorite_genres),
                favorite_languages = VALUES(favorite_languages),
                favorite_moods = VALUES(favorite_moods),
                onboarding_completed = VALUES(onboarding_completed)
            """,
            (
                user_id,
                json.dumps(favorite_genres),
                json.dumps(favorite_languages),
                json.dumps(favorite_moods),
                int(onboarding_completed),
            ),
        )
        conn.commit()
        return jsonify({
            "message": "Preferences saved",
            "favorite_genres": favorite_genres,
            "favorite_languages": favorite_languages,
            "favorite_moods": favorite_moods,
            "onboarding_completed": onboarding_completed,
        })
    except mysql.connector.Error:
        logger.exception("Failed to save onboarding preferences for user_id=%s", user_id)
        return jsonify({"message": "Internal server error"}), 500
    finally:
        if conn:
            conn.close()


@app.route("/api/user/taste-profile", methods=["GET"])
@require_auth
def get_taste_profile():
    user_id = request.user.get("user_id")
    conn = None
    try:
        conn = get_db()
        cursor = conn.cursor(dictionary=True)
        return jsonify(build_taste_profile(cursor, user_id))
    except mysql.connector.Error:
        logger.exception("Failed to build taste profile for user_id=%s", user_id)
        return jsonify({"message": "Internal server error"}), 500
    finally:
        if conn:
            conn.close()


@app.route("/api/recommendations", methods=["GET"])
@require_auth
def get_recommendations():
    user_id = request.user.get("user_id")
    conn = None
    try:
        conn = get_db()
        cursor = conn.cursor(dictionary=True)

        profile = build_taste_profile(cursor, user_id)
        preferences = profile["preferences"]

        cursor.execute(
            """
            SELECT r.movie_id, r.rating, m.title, m.genre, m.language
            FROM reviews r
            JOIN movies m ON r.movie_id = m.movie_id
            WHERE r.user_id = %s
            ORDER BY r.rating DESC, r.review_date DESC
            """,
            (user_id,),
        )
        user_reviews = cursor.fetchall()
        watched_movie_ids = [row["movie_id"] for row in user_reviews]
        top_rated_movies = [row for row in user_reviews if float(row.get("rating") or 0) >= 4][:5]

        liked_genres = {}
        liked_languages = {}
        for review in user_reviews:
            rating = float(review.get("rating") or 0)
            if rating >= 4 and review.get("genre"):
                liked_genres[review["genre"]] = liked_genres.get(review["genre"], 0) + 1
            if rating >= 4 and review.get("language"):
                liked_languages[review["language"]] = liked_languages.get(review["language"], 0) + 1

        cursor.execute(
            """
            SELECT m.*,
                   COALESCE(AVG(r.rating), 0) AS avg_rating,
                   COUNT(r.review_id) AS review_count
            FROM movies m
            LEFT JOIN reviews r ON m.movie_id = r.movie_id
            GROUP BY m.movie_id
            ORDER BY m.release_year DESC, m.movie_id DESC
            """
        )
        candidates = cursor.fetchall()

        recommendations = []
        for movie in candidates:
            if movie["movie_id"] in watched_movie_ids:
                continue

            score = 0.0
            signals = []
            explanation_type = "general"
            movie_genre = movie.get("genre")
            movie_language = movie.get("language")
            movie_moods = [
                mood for mood, mapped_genres in MOOD_GENRE_MAP.items()
                if movie_genre in mapped_genres
            ]

            if movie_genre and movie_genre in preferences["favorite_genres"]:
                score += 3
                signals.append(f"Matches your favorite {movie_genre.lower()} picks")
                explanation_type = "genre_preference"
            elif movie_genre and movie_genre in liked_genres:
                score += 3 + min(liked_genres[movie_genre], 2)
                signals.append(f"You rate {movie_genre.lower()} movies highly")
                explanation_type = "genre_preference"

            if movie_language and movie_language in preferences["favorite_languages"]:
                score += 2
                signals.append(f"Fits your {movie_language.lower()} watch pattern")
                if explanation_type == "general":
                    explanation_type = "language_preference"
            elif movie_language and movie_language in liked_languages:
                score += 2
                signals.append(f"Matches your preferred {movie_language.lower()} titles")
                if explanation_type == "general":
                    explanation_type = "language_preference"

            matched_moods = [mood for mood in preferences["favorite_moods"] if mood in movie_moods]
            if matched_moods:
                score += 2 * len(matched_moods)
                signals.append(f"Leans {matched_moods[0]}")
                if explanation_type == "general":
                    explanation_type = "mood_match"

            if top_rated_movies and any(top_movie.get("genre") == movie_genre for top_movie in top_rated_movies):
                score += 4
                reference = next(top_movie for top_movie in top_rated_movies if top_movie.get("genre") == movie_genre)
                signals.append(f"Close to '{reference['title']}' that you liked")
                explanation_type = "similar_to_liked"

            community_rating = float(movie.get("avg_rating") or 0)
            review_count = int(movie.get("review_count") or 0)
            score += community_rating
            score += min(review_count / 5, 2)

            if community_rating >= 4.3 and review_count >= 3:
                signals.append(f"Community favorite at {community_rating:.1f} stars")
                if explanation_type == "general":
                    explanation_type = "high_rated"
            elif review_count >= 5:
                signals.append("Trending with strong review activity")
                if explanation_type == "general":
                    explanation_type = "trending"

            movie["recommendation_score"] = round(score, 2)
            movie["recommendation_reason"] = signals[0] if signals else "Popular in the catalog right now"
            movie["explanation_type"] = explanation_type
            recommendations.append(movie)

        recommendations.sort(
            key=lambda movie: (
                float(movie.get("recommendation_score") or 0),
                float(movie.get("avg_rating") or 0),
                int(movie.get("review_count") or 0),
                int(movie.get("release_year") or 0),
            ),
            reverse=True,
        )

        return jsonify({
            "recommendations": recommendations[:10],
            "preferred_genres": profile["insights"]["top_genres"] or preferences["favorite_genres"],
            "algorithm": "personalized-onboarding-v1",
            "user_watch_count": len(watched_movie_ids),
            "taste_summary": profile["summary"],
            "onboarding_completed": preferences["onboarding_completed"],
        })

    except mysql.connector.Error:
        logger.exception("Failed to generate recommendations for user_id=%s", user_id)
        return jsonify({"message": "Internal server error"}), 500
    finally:
        if conn:
            conn.close()

@app.route("/api/trust-heatmap/<int:movie_id>", methods=["GET"])
def get_trust_heatmap(movie_id):
    """Get trust heatmap data: rating consistency and reviewer credibility"""
    conn = None
    try:
        conn = get_db()
        cursor = conn.cursor(dictionary=True)
        
        # Get all reviews for this movie
        cursor.execute(
            """
            SELECT r.rating, r.user_id, u.name, COUNT(ur.review_id) as user_review_count
            FROM reviews r
            JOIN users u ON r.user_id = u.user_id
            LEFT JOIN reviews ur ON u.user_id = ur.user_id
            WHERE r.movie_id = %s
            GROUP BY r.review_id, r.rating, r.user_id, u.name, r.review_date
            ORDER BY r.review_date DESC
            """,
            (movie_id,)
        )
        
        reviews = cursor.fetchall()
        
        if not reviews:
            return jsonify({
                "rating_consistency": 0,
                "reviewer_credibility": 0,
                "trust_score": 0,
                "review_count": 0,
                "average_rating": 0
            }), 200
        
        ratings = [float(r['rating']) for r in reviews]
        
        # 1. CONSISTENCY: Calculate standard deviation and convert to 0-100 score
        # Lower std dev = higher consistency
        import statistics
        avg_rating = statistics.mean(ratings)
        if len(ratings) > 1:
            std_dev = statistics.stdev(ratings)
            # Max reasonable std dev is ~2 (full range), convert to 0-100
            consistency = max(0, 100 - (std_dev * 25))
        else:
            consistency = 100  # Single review = perfect consistency
        
        # 2. CREDIBILITY: Based on reviewer activity and rating patterns
        # Reviewers with more reviews are more credible
        credibility_scores = []
        for review in reviews:
            review_count = review['user_review_count']
            # More reviews = higher credibility (1-10 reviews = 40-100 points)
            activity_score = min(100, 30 + (review_count * 7))
            
            # Rating proximity to average (within 0.5 = better)
            deviation = abs(float(review['rating']) - avg_rating)
            proximity_score = max(0, 100 - (deviation * 40))
            
            # Combined credibility
            credibility = (activity_score * 0.6) + (proximity_score * 0.4)
            credibility_scores.append(credibility)
        
        avg_credibility = statistics.mean(credibility_scores) if credibility_scores else 0
        
        # 3. TRUST SCORE: Weighted average
        trust_score = (consistency * 0.4) + (avg_credibility * 0.6)
        
        return jsonify({
            "rating_consistency": round(consistency, 1),
            "reviewer_credibility": round(avg_credibility, 1),
            "trust_score": round(trust_score, 1),
            "review_count": len(reviews),
            "average_rating": round(avg_rating, 2),
            "rating_distribution": {
                "min": min(ratings),
                "max": max(ratings),
                "std_dev": round(statistics.stdev(ratings), 2) if len(ratings) > 1 else 0
            }
        }), 200
        
    except Exception as e:
        logger.exception("Failed to get trust heatmap for movie_id=%s: %s", movie_id, e)
        return jsonify({"message": "Internal server error"}), 500
    finally:
        if conn:
            conn.close()


@app.route("/api/decision-trace", methods=["POST"])
def record_decision_trace():
    """Record a decision trace: how user navigated to a movie"""
    import json as json_lib
    try:
        data = request.get_json()
        # Take the user from the token, never from the request body.
        auth_header = request.headers.get("Authorization", "")
        payload = verify_jwt_token(auth_header.partition(" ")[2]) if auth_header else None
        user_id = payload.get("user_id") if payload else None
        movie_id = data.get("movie_id")
        trace_path = data.get("trace_path", [])  # List of steps
        decision_source = data.get("decision_source", "browse")  # search, filter, trending, recommendation, browse, direct
        time_spent = data.get("time_spent_seconds", 0)
        
        if not movie_id or not trace_path:
            return jsonify({"message": "Missing required fields"}), 400
        
        conn = get_db()
        cursor = conn.cursor()
        
        # Generate human-readable trace summary
        trace_summary = " → ".join(trace_path[:5])  # First 5 steps
        
        cursor.execute(
            """
            INSERT INTO decision_traces 
            (user_id, movie_id, trace_path, trace_summary, decision_source, num_steps, time_spent_seconds)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            (user_id, movie_id, json_lib.dumps(trace_path), trace_summary, 
             decision_source, len(trace_path), time_spent)
        )
        conn.commit()
        trace_id = cursor.lastrowid
        conn.close()
        
        logger.info(f"Recorded decision trace {trace_id} for movie {movie_id} via {decision_source}")
        return jsonify({
            "trace_id": trace_id,
            "trace_summary": trace_summary,
            "decision_source": decision_source
        }), 201
        
    except Exception as e:
        logger.exception("Failed to record decision trace: %s", e)
        return jsonify({"message": "Internal server error"}), 500


@app.route("/api/decision-trace/<int:movie_id>", methods=["GET"])
def get_movie_decision_traces(movie_id):
    """Get all decision traces for a movie with analytics"""
    import json as json_lib
    try:
        conn = get_db()
        cursor = conn.cursor(dictionary=True)
        
        # Get all traces for this movie
        cursor.execute(
            """
            SELECT trace_id, user_id, trace_path, trace_summary, decision_source, 
                   num_steps, time_spent_seconds, created_at
            FROM decision_traces
            WHERE movie_id = %s
            ORDER BY created_at DESC
            LIMIT 100
            """,
            (movie_id,)
        )
        
        traces = cursor.fetchall()
        
        # Parse JSON paths and aggregate analytics
        parsed_traces = []
        decision_sources = {}
        avg_steps = 0
        
        for trace in traces:
            trace['trace_path'] = json_lib.loads(trace['trace_path'])
            parsed_traces.append(trace)
            
            source = trace['decision_source']
            decision_sources[source] = decision_sources.get(source, 0) + 1
            avg_steps += trace['num_steps']
        
        avg_steps = avg_steps / len(traces) if traces else 0
        
        # Find most common decision path
        path_frequencies = {}
        for trace in parsed_traces:
            path_key = " → ".join(trace['trace_path'][:4])
            path_frequencies[path_key] = path_frequencies.get(path_key, 0) + 1
        
        most_common_path = max(path_frequencies, key=path_frequencies.get) if path_frequencies else None
        
        conn.close()
        
        return jsonify({
            "total_traces": len(traces),
            "traces": parsed_traces[:10],  # Return latest 10
            "analytics": {
                "decision_sources": decision_sources,
                "average_steps": round(avg_steps, 1),
                "most_common_path": most_common_path,
                "path_distribution": path_frequencies
            }
        }), 200
        
    except Exception as e:
        logger.exception("Failed to get decision traces for movie %s: %s", movie_id, e)
        return jsonify({"message": "Internal server error"}), 500


@app.route("/api/user/decision-traces", methods=["GET"])
@require_auth
def get_user_decision_traces():
    """Get user's decision traces for behavioral analysis"""
    try:
        user_id = request.user.get('user_id')
        limit = request.args.get('limit', 20, type=int)
        
        conn = get_db()
        cursor = conn.cursor(dictionary=True)
        
        cursor.execute(
            """
            SELECT dt.trace_id, dt.movie_id, m.title, dt.trace_path, dt.trace_summary, 
                   dt.decision_source, dt.num_steps, dt.time_spent_seconds, dt.created_at
            FROM decision_traces dt
            JOIN movies m ON dt.movie_id = m.movie_id
            WHERE dt.user_id = %s
            ORDER BY dt.created_at DESC
            LIMIT %s
            """,
            (user_id, limit)
        )
        
        traces = cursor.fetchall()
        
        # Parse JSON and generate analytics
        import json as json_lib
        parsed_traces = []
        decision_behavior = {
            'search': 0, 'filter': 0, 'trending': 0, 
            'recommendation': 0, 'browse': 0, 'direct': 0
        }
        avg_steps_taken = 0
        
        for trace in traces:
            trace['trace_path'] = json_lib.loads(trace['trace_path'])
            parsed_traces.append(trace)
            decision_behavior[trace['decision_source']] += 1
            avg_steps_taken += trace['num_steps']
        
        avg_steps_taken = avg_steps_taken / len(traces) if traces else 0
        
        # Identify user's preferred decision method
        preferred_source = max(decision_behavior, key=decision_behavior.get)
        
        conn.close()
        
        return jsonify({
            "traces": parsed_traces,
            "user_behavior": {
                "total_traces": len(traces),
                "decision_methods": decision_behavior,
                "preferred_method": preferred_source,
                "average_decision_steps": round(avg_steps_taken, 1)
            }
        }), 200
        
    except Exception as e:
        logger.exception("Failed to get user decision traces: %s", e)
        return jsonify({"message": "Internal server error"}), 500


@app.route("/api/explain-algorithm/<int:movie_id>", methods=["GET"])
def explain_algorithm(movie_id):
    """Explain why a movie is being shown - transparency in recommendations"""
    try:
        user_id = None
        auth_header = request.headers.get('Authorization')
        if auth_header:
            try:
                token = auth_header.split(' ')[1]
                payload = verify_jwt_token(token)
                if payload:
                    user_id = payload.get('user_id')
            except:
                pass
        
        conn = get_db()
        cursor = conn.cursor(dictionary=True)
        
        # Get movie details
        cursor.execute(
            """
            SELECT m.title, m.genre, COALESCE(AVG(r.rating), 0) AS avg_rating,
                   COUNT(r.review_id) AS review_count
            FROM movies m
            LEFT JOIN reviews r ON r.movie_id = m.movie_id
            WHERE m.movie_id = %s
            GROUP BY m.movie_id, m.title, m.genre
            """,
            (movie_id,)
        )
        movie = cursor.fetchone()
        
        if not movie:
            conn.close()
            return jsonify({"message": "Movie not found"}), 404
        
        explanation = {
            "movie": {
                "id": movie_id,
                "title": movie['title'],
                "genre": movie['genre'],
                "rating": float(movie['avg_rating']) if movie['avg_rating'] else 0,
                "review_count": movie['review_count']
            },
            "factors": {
                "personalization": [],
                "filters": [],
                "popularity": [],
                "trending": []
            },
            "scores": {
                "personalization_score": 0,
                "filter_match_score": 0,
                "popularity_score": 0,
                "overall_score": 0
            }
        }
        
        # 1. PERSONALIZATION FACTORS (if user logged in)
        if user_id:
            cursor.execute(
                """
                SELECT r.rating, m.genre FROM reviews r
                JOIN movies m ON r.movie_id = m.movie_id
                WHERE r.user_id = %s AND r.rating >= 4.0
                ORDER BY r.review_date DESC LIMIT 10
                """,
                (user_id,)
            )
            liked_movies = cursor.fetchall()
            
            if liked_movies:
                genre_matches = sum(1 for m in liked_movies if m['genre'] == movie['genre'])
                personalization_score = (genre_matches / len(liked_movies) * 100)
                
                if genre_matches > 0:
                    explanation["factors"]["personalization"].append({
                        "reason": "Genre Match",
                        "description": f"You rated {genre_matches} {movie['genre']} movies highly",
                        "weight": "40%",
                        "emoji": "🎬"
                    })
                
                explanation["scores"]["personalization_score"] = round(personalization_score, 1)
        
        # 2. FILTER MATCHING
        filter_matches = []
        
        if movie['avg_rating'] >= 4.5:
            filter_matches.append({
                "filter": "High Rated",
                "criteria": "Rating ≥ 4.5⭐",
                "met": True,
                "value": f"{movie['avg_rating']:.1f}⭐",
                "emoji": "⭐"
            })
        
        if movie['avg_rating'] >= 4.0:
            filter_matches.append({
                "filter": "Quality Threshold",
                "criteria": "Rating ≥ 4.0⭐",
                "met": True,
                "value": f"{movie['avg_rating']:.1f}⭐",
                "emoji": "✅"
            })
        
        if movie['review_count'] >= 50:
            filter_matches.append({
                "filter": "Community Consensus",
                "criteria": "≥50 verified reviews",
                "met": True,
                "value": f"{movie['review_count']} reviews",
                "emoji": "👥"
            })
        
        explanation["factors"]["filters"] = filter_matches
        filter_score = (len(filter_matches) / 3 * 100) if filter_matches else 0
        explanation["scores"]["filter_match_score"] = round(filter_score, 1)
        
        # 3. POPULARITY METRICS
        cursor.execute(
            """
            SELECT COUNT(*) AS total FROM (
                SELECT COALESCE(AVG(r.rating), 0) AS avg_rating
                FROM movies m LEFT JOIN reviews r ON r.movie_id = m.movie_id
                GROUP BY m.movie_id
            ) AS ratings
            WHERE avg_rating <= %s
            """,
            (movie['avg_rating'],)
        )
        total_movies = cursor.fetchone()['total']
        cursor.execute("SELECT COUNT(*) as count FROM movies")
        all_movies_count = cursor.fetchone()['count']
        
        percentile = (total_movies / all_movies_count * 100) if all_movies_count > 0 else 0
        
        explanation["factors"]["popularity"] = [
            {
                "metric": "Rating Percentile",
                "value": f"Top {100 - percentile:.0f}%",
                "description": f"Higher rated than {percentile:.0f}% of movies",
                "emoji": "📊"
            },
            {
                "metric": "Review Volume",
                "value": f"{movie['review_count']} reviews",
                "description": "Indicator of community engagement",
                "emoji": "💬"
            },
            {
                "metric": "Average Rating",
                "value": f"{movie['avg_rating']:.1f}/5.0",
                "description": "Community consensus score",
                "emoji": "⭐"
            }
        ]
        
        popularity_score = (percentile + (min(movie['review_count'], 100) / 100 * 50)) / 2
        explanation["scores"]["popularity_score"] = round(popularity_score, 1)
        
        # 4. TRENDING INDICATORS
        cursor.execute(
            """
            SELECT COUNT(*) as recent_reviews FROM reviews
            WHERE movie_id = %s AND review_date >= DATE_SUB(NOW(), INTERVAL 7 DAY)
            """,
            (movie_id,)
        )
        recent_reviews = cursor.fetchone()['recent_reviews']
        
        if recent_reviews > 5:
            explanation["factors"]["trending"].append({
                "indicator": "Recent Activity",
                "value": f"{recent_reviews} reviews in last 7 days",
                "emoji": "📈"
            })
        
        # 5. OVERALL SCORE
        overall_score = (
            (explanation["scores"]["personalization_score"] * 0.4) +
            (explanation["scores"]["filter_match_score"] * 0.3) +
            (explanation["scores"]["popularity_score"] * 0.3)
        )
        explanation["scores"]["overall_score"] = round(overall_score, 1)
        
        explanation["summary"] = (
            f"This movie is shown because it scores {overall_score:.0f}/100 based on "
            f"popularity ({explanation['scores']['popularity_score']:.0f}%), "
            f"quality filters ({explanation['scores']['filter_match_score']:.0f}%), "
            f"and " + ("your preferences" if user_id and explanation["scores"]["personalization_score"] > 0 else "recommendations") + "."
        )
        
        conn.close()
        
        return jsonify(explanation), 200
        
    except Exception as e:
        logger.exception("Failed to explain algorithm for movie %s: %s", movie_id, e)
        return jsonify({"message": "Internal server error"}), 500


if __name__ == "__main__":
    # Register a generic error handler to log unexpected exceptions
    @app.errorhandler(Exception)
    def handle_exception(e):
        logger.exception("Unhandled exception: %s", e)
        return jsonify({"message": "Internal server error"}), 500

    debug_flag = os.getenv("FLASK_DEBUG", "false").lower() == "true"
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", 5000)), debug=debug_flag)
