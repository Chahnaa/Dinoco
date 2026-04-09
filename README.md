# Dinoco

Movie Review application with a Python backend and a React + TypeScript frontend.

## Structure
- movie-review-backend: Flask API, database schema, and Docker setup
- movie-review-frontend: React app with Tailwind styling

## Run Locally

Use two terminals: one for the backend and one for the frontend.

### 1. Start the backend

Make sure Docker Desktop is installed and running first.

```bash
open -a Docker
```

Then start the backend from the project root:

```bash
cd "/Users/chahnasumeet/Movie Review/movie-review-backend"
docker-compose up --build
```

The backend will be available at:

```bash
http://127.0.0.1:5002
```

Keep this terminal running.

### 2. Start the frontend

Open a second terminal and run:

```bash
cd "/Users/chahnasumeet/Movie Review/movie-review-frontend"
npm install
npm start
```

The frontend will be available at:

```bash
http://localhost:3000
```

The frontend is already configured to call the backend at:

```bash
http://127.0.0.1:5002/api
```

### 3. Open the website

Open this URL in your browser:

```bash
http://localhost:3000
```

## Stop the app

To stop the frontend, press `Ctrl + C` in the frontend terminal.

To stop the backend, press `Ctrl + C` in the backend terminal, then optionally clean up containers with:

```bash
cd "/Users/chahnasumeet/Movie Review/movie-review-backend"
docker-compose down
```

## Notes

- If you see a Docker warning about `version` being obsolete in `docker-compose.yml`, it is not blocking startup.
- If Docker is not running, `docker-compose up --build` will fail until Docker Desktop has fully started.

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

See `SETUP_PROGRESS.md` for additional setup details.
