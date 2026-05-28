# Intelligent UBA Platform

Production-oriented Insider Threat Detection platform using FastAPI, async Elasticsearch, MongoDB, WebSockets, React, Vite, Tailwind, TanStack Query/Table/Virtual, Recharts, and Zustand.

## Run

1. Copy `.env.example` to `.env` and set `ES_PASSWORD` plus any local MongoDB/Elasticsearch changes.
2. Install backend dependencies:
   ```bash
   python -m pip install -r requirements.txt
   ```
3. Install frontend dependencies:
   ```bash
   npm install --prefix frontend
   ```
4. Start services:
   ```bash
   cd backend && python -m uvicorn main:app --host 0.0.0.0 --port 8000 --reload
   cd frontend && npm run dev
   ```

Frontend: `http://localhost:5173`

Backend health: `http://localhost:8000/health`

MongoDB and Elasticsearch must be reachable before the backend can complete startup because the app initializes indexes, settings, and caches during FastAPI lifespan startup.
