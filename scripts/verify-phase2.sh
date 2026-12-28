#!/usr/bin/env bash
set -euo pipefail

echo "==> 1. Validating docker-compose.yml"
docker compose config --quiet

echo "==> 2. Building & starting OpsNexus containers"
docker compose up --build -d --wait

echo "==> 3. Checking non-root runtime users"
BACKEND_UID=$(docker exec opsnexus-backend id -u)
FRONTEND_UID=$(docker exec opsnexus-frontend id -u)
echo "    backend UID:  ${BACKEND_UID} (expected 10001)"
echo "    frontend UID: ${FRONTEND_UID} (expected 101)"
test "${BACKEND_UID}" = "10001"
test "${FRONTEND_UID}" = "101"

echo "==> 4. Probing health, proxy, and metrics endpoints"
curl -fsS http://127.0.0.1:8000/health/live | grep -q '"alive"'
curl -fsS http://127.0.0.1:8000/health/ready | grep -q '"ok"'
curl -fsS http://127.0.0.1:8080/nginx-health | grep -q 'ok'
curl -fsS http://127.0.0.1:8080/api/v1/auth/status | grep -q 'authenticated'
curl -fsS http://127.0.0.1:8080/metrics | grep -q 'opsnexus_http_requests_total'

echo "==> 5. Verifying SQLite persistence across backend restart"
docker exec opsnexus-backend test -f /data/opsnexus.db
docker compose restart backend
docker compose up -d --wait backend
docker exec opsnexus-backend test -f /data/opsnexus.db
curl -fsS http://127.0.0.1:8080/health/ready | grep -q '"ok"'

echo "==> Phase 2 Docker Compose verification PASSED."
echo "    Open http://127.0.0.1:8080 in your browser."
echo "    Stop cleanly with: docker compose down (keeps opsnexus_data volume)."
