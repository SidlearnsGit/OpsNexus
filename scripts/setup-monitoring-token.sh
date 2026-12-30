#!/usr/bin/env bash
# Generate a local random bearer token for authenticated Prometheus scraping (Compose).
# Writes to gitignored secrets/metrics_token and updates .env OPSNEXUS_METRICS_TOKEN.
set -euo pipefail
cd "$(dirname "$0")/.."

mkdir -p secrets
chmod 700 secrets

if [[ ! -s secrets/metrics_token ]]; then
  if command -v openssl >/dev/null 2>&1; then
    openssl rand -hex 24 > secrets/metrics_token
  else
    python3 -c "import secrets; print(secrets.token_hex(24))" > secrets/metrics_token
  fi
  chmod 600 secrets/metrics_token
  echo "Generated secrets/metrics_token (gitignored)."
else
  echo "Existing secrets/metrics_token preserved."
fi

TOKEN="$(tr -d '[:space:]' < secrets/metrics_token)"
touch .env
if grep -q '^OPSNEXUS_METRICS_TOKEN=' .env; then
  sed -i -E "s|^OPSNEXUS_METRICS_TOKEN=.*|OPSNEXUS_METRICS_TOKEN=${TOKEN}|" .env
else
  printf '\nOPSNEXUS_METRICS_TOKEN=%s\n' "${TOKEN}" >> .env
fi
chmod 600 .env
echo "Updated .env OPSNEXUS_METRICS_TOKEN to match secrets/metrics_token."
echo "Enable authorization.credentials_file in monitoring/prometheus/prometheus.yml and start Compose."
