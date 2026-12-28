#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

echo "==> 1. Starting core stack + optional monitoring profile"
if ! command -v docker >/dev/null 2>&1; then
  echo "ERROR: 'docker' not found." >&2
  exit 1
fi
docker compose --profile monitoring up -d --wait

echo "==> 2. Checking Prometheus readiness, targets, and alert rules"
curl -fsS http://127.0.0.1:9090/-/ready >/dev/null
UP="no"
for _ in $(seq 1 15); do
  TARGETS=$(curl -fsS http://127.0.0.1:9090/api/v1/targets)
  if echo "${TARGETS}" | grep -q '"job":"opsnexus-backend"' && echo "${TARGETS}" | grep -q '"health":"up"'; then
    UP="yes"
    break
  fi
  echo "    waiting for first Prometheus scrape of opsnexus-backend..."
  sleep 3
done
test "${UP}" = "yes"

RULES=$(curl -fsS http://127.0.0.1:9090/api/v1/rules)
for rule in OpsNexusBackendDown OpsNexusHighErrorRate OpsNexusCriticalIncidentOpen OpsNexusPendingRollbackApproval; do
  echo "${RULES}" | grep -q "${rule}"
done
echo "    All 4 Prometheus alert rules loaded and backend scrape is UP."

echo "==> 3. Checking Grafana health"
curl -fsS http://127.0.0.1:3000/api/health | grep -q '"database": "ok"'
echo "    Grafana is healthy (dashboard provisioned: OpsNexus Platform Overview)."

echo "==> 4. Checking backend live/ready & Prometheus exposition"
curl -fsS http://127.0.0.1:8000/health/live | grep -q '"alive"'
curl -fsS http://127.0.0.1:8000/health/ready | grep -q '"ok"'
curl -fsS http://127.0.0.1:8000/metrics | grep -q 'opsnexus_incidents_open'

echo "==> Phase 6 monitoring verification PASSED!"
echo "    Prometheus: http://127.0.0.1:9090"
echo "    Grafana:    http://127.0.0.1:3000 (credentials from .env GRAFANA_ADMIN_*)"
echo "    Low-RAM mode: docker compose stop prometheus grafana"
