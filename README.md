# Dinoco

Movie Review application with a Python backend and a React + TypeScript frontend.

## Structure
- movie-review-backend: Flask API, database schema, and Docker setup
- movie-review-frontend: React app with Tailwind styling

## Features

- Email-code sign-in and password reset
- Reviews and star ratings, one per person per film
- Recommendations based on your taste, with the reason for each pick
- Browse by mood, genre, rating or title
- Admin dashboard for managing films and viewing activity

## Run Locally

You need [Docker Desktop](https://www.docker.com/products/docker-desktop/) and [Node.js](https://nodejs.org/). Start Docker Desktop, then use two terminals.

**1. Backend** (http://127.0.0.1:5002)

```bash
cd movie-review-backend
docker compose up --build
```

The first start creates the database and adds 56 sample films. If you ran an older version, its database is kept. To start fresh, run `docker compose down -v` first. This deletes all local accounts and reviews.

**2. Frontend** (http://localhost:3000)

```bash
cd movie-review-frontend
npm install
npm start
```

No email server is needed locally: login codes appear on the sign-in page.

Sign-up looks up the email's domain, so use a real one such as `gmail.com`. An address with a made-up domain is refused.

### Create an admin account

With the backend running, choose your own email and password:

```bash
cd movie-review-backend
docker compose exec -e ADMIN_EMAIL=you@example.com -e ADMIN_PASSWORD=choose-a-password backend python seed_admin.py
```

## Test

The backend tests need the database from step 1 to be running. They add test accounts and reviews to it.

```bash
cd movie-review-backend
pip install -r requirements.txt pytest
pytest

cd ../movie-review-frontend
npm test
```

## Deploy on Render (Permanent Link)
This repo includes `render.yaml` for a two-service deployment (Flask API + React static site).

1. Push your latest changes to GitHub.
2. In Render, choose **New + → Blueprint** and select this repo.
3. When prompted, set environment variables:
	 - Backend service:
		 - `DB_HOST`, `DB_USER`, `DB_PASSWORD`, `DB_NAME`
		 - `SECRET_KEY`
		 - Email, needed for sign-in codes: `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASS`, `SMTP_FROM`, `SMTP_USE_TLS`
	 - Frontend service:
		 - `REACT_APP_API_URL` = https://<your-backend-service>.onrender.com/api
   Do not set `APP_ENV=development` on a public site: it shows login codes to anyone.
4. Deploy. Render will build the frontend and publish a permanent URL.

See `SETUP_PROGRESS.md` for additional setup details.
