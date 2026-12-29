#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

MODE="${1:-auto}" # auto | docker | monitoring | local | stop

docker_ready() {
  command -v docker >/dev/null 2>&1 && docker info >/dev/null 2>&1
}

if [ "${MODE}" = "stop" ]; then
  if [ -f .opsnexus-pids/backend.pid ]; then
    kill "$(cat .opsnexus-pids/backend.pid)" 2>/dev/null || true
    rm -f .opsnexus-pids/backend.pid
  fi
  if [ -f .opsnexus-pids/frontend.pid ]; then
    kill "$(cat .opsnexus-pids/frontend.pid)" 2>/dev/null || true
    rm -f .opsnexus-pids/frontend.pid
  fi
  if docker_ready; then
    docker compose --profile monitoring down
  fi
  echo "==> OpsNexus stopped cleanly."
  exit 0
fi

USE_DOCKER="no"
if [ "${MODE}" = "docker" ] || [ "${MODE}" = "monitoring" ]; then
  docker_ready || { echo "ERROR: Docker is not installed or not running." >&2; exit 1; }
  USE_DOCKER="yes"
elif [ "${MODE}" = "auto" ] && docker_ready; then
  USE_DOCKER="yes"
fi

if [ "${USE_DOCKER}" = "yes" ]; then
  [ -f .env ] || cp .env.example .env
  if [ "${MODE}" = "monitoring" ]; then
    docker compose --profile monitoring up -d --wait
    echo "==> OpsNexus UI: http://127.0.0.1:8080"
    echo "==> Prometheus:  http://127.0.0.1:9090"
    echo "==> Grafana:     http://127.0.0.1:3000"
  else
    docker compose up -d --wait
    echo "==> OpsNexus UI: http://127.0.0.1:8080"
  fi
  echo "==> API Docs:    http://127.0.0.1:8000/docs"
  echo "==> Stop with:   ./scripts/start-local.sh stop"
  exit 0
fi

echo "==> Starting OpsNexus in local mode (no Docker required)..."
command -v python3 >/dev/null 2>&1 || { echo "ERROR: python3 (3.11+) is required." >&2; exit 1; }
command -v node >/dev/null 2>&1 || { echo "ERROR: node (20+) is required." >&2; exit 1; }

if [ ! -x backend/.venv/bin/uvicorn ]; then
  echo "    Creating Python virtual environment..."
  python3 -m venv backend/.venv
  backend/.venv/bin/pip install -r backend/requirements.txt
fi

if [ ! -d frontend/node_modules ]; then
  echo "    Installing frontend dependencies..."
  npm --prefix frontend install
fi

mkdir -p .opsnexus-pids
backend/.venv/bin/uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000 >.opsnexus-pids/backend.log 2>&1 &
echo $! > .opsnexus-pids/backend.pid
./frontend/node_modules/.bin/vite frontend --host 127.0.0.1 --port 5173 >.opsnexus-pids/frontend.log 2>&1 &
echo $! > .opsnexus-pids/frontend.pid

sleep 2
echo "==> OpsNexus is running locally!"
echo "    OpsNexus UI: http://127.0.0.1:5173"
echo "    API Docs:    http://127.0.0.1:8000/docs"
echo "    Metrics:     http://127.0.0.1:8000/metrics"
echo "    Logs:        .opsnexus-pids/backend.log, .opsnexus-pids/frontend.log"
echo "    Stop with:   ./scripts/start-local.sh stop"
