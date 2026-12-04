#!/usr/bin/env bash
set -e
ROOT_DIR="$(cd "$(dirname "$0")" && pwd)"

echo "Starting WRIS Backend (FastAPI on :8000)..."
(cd "$ROOT_DIR/backend" && uv run uvicorn app.main:app --host 127.0.0.1 --port 8000) &
BACK_PID=$!

echo "Starting WRIS Frontend (Vite on :5173)..."
(cd "$ROOT_DIR/frontend" && npm run dev -- --host 127.0.0.1 --port 5173) &
FRONT_PID=$!

trap "kill $BACK_PID $FRONT_PID 2>/dev/null || true" EXIT
wait
