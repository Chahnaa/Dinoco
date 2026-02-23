# Dinoco

Movie Review application with a Python backend and a React + TypeScript frontend.

## Structure
- movie-review-backend: Flask API, database schema, and Docker setup
- movie-review-frontend: React app with Tailwind styling

## Setup
### Backend
1. Navigate to `movie-review-backend`
2. Create a virtual environment and install dependencies from `requirements.txt`
3. Run the app with `python app.py`

### Frontend
1. Navigate to `movie-review-frontend`
2. Install dependencies with `npm install`
3. Start the dev server with `npm start`

## Deploy on Render (Permanent Link)
This repo includes `render.yaml` for a two-service deployment (Flask API + React static site).

1. Push your latest changes to GitHub.
2. In Render, choose **New + → Blueprint** and select this repo.
3. When prompted, set environment variables:
	 - Backend service:
		 - `DB_HOST`, `DB_USER`, `DB_PASSWORD`, `DB_NAME`
		 - `SECRET_KEY`
		 - Optional email: `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASS`, `SMTP_FROM`, `SMTP_USE_TLS`
	 - Frontend service:
		 - `REACT_APP_API_URL` = https://<your-backend-service>.onrender.com/api
4. Deploy. Render will build the frontend and publish a permanent URL.

## Notes
See SETUP_PROGRESS.md for additional setup details.
