#!/usr/bin/env bash
set -euo pipefail

(cd backend && uvicorn main:app --host 0.0.0.0 --port 8000 --reload) &
(cd frontend && npm run dev) &
wait
