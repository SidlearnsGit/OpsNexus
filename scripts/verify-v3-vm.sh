#!/usr/bin/env bash
# OpsNexus v3 non-destructive verification harness for Rocky Linux 9 VM (K3s + Docker + Argo CD).
# Captures timestamped evidence without deleting user data, SQLite DBs, or PVCs.
set -euo pipefail
cd "$(dirname "$0")/.."

NS="${NAMESPACE:-opsnexus}"
RELEASE="${RELEASE:-opsnexus-demo}"
EVIDENCE_DIR="${EVIDENCE_DIR:-evidence/v3}"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
REPORT="${EVIDENCE_DIR}/vm-verification-${STAMP}.txt"
mkdir -p "${EVIDENCE_DIR}"

exec > >(tee -a "${REPORT}") 2>&1

echo "============================================================"
echo "OpsNexus v3 VM Verification Report (${STAMP})"
echo "Branch: $(git branch --show-current) | Commit: $(git rev-parse --short HEAD)"
echo "============================================================"

echo ""
echo "--- [1/6] Supply-Chain Pinning Check ---"
grep -n 'uses:' .github/workflows/ci.yml .github/workflows/rollback.yml || true

echo ""
echo "--- [2/6] Docker Compose Hardening Check ---"
if command -v docker >/dev/null 2>&1; then
  docker compose config -q && echo "PASS: docker compose config valid"
  docker compose ps || true
  if curl -sf http://127.0.0.1:8000/health/ready >/dev/null 2>&1; then
    FE_CODE=$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8080/metrics || true)
    BE_CODE=$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8000/metrics || true)
    echo "Compose /metrics check -> frontend=${FE_CODE} (expect 403), backend=${BE_CODE} (expect 401 without token)"
    if [[ -s secrets/metrics_token ]]; then
      TOK=$(tr -d '[:space:]' < secrets/metrics_token)
      AUTH_CODE=$(curl -s -o /dev/null -w '%{http_code}' -H "Authorization: Bearer ${TOK}" http://127.0.0.1:8000/metrics || true)
      echo "Compose authenticated /metrics check -> backend=${AUTH_CODE} (expect 200)"
    fi
  else
    echo "INFO: Compose backend not currently running (skipped live HTTP probe)."
  fi
else
  echo "SKIP: docker CLI not found"
fi

echo ""
echo "--- [3/6] Helm & K3s Hardening Check ---"
if command -v helm >/dev/null 2>&1 && command -v kubectl >/dev/null 2>&1; then
  helm lint helm/opsnexus -f helm/opsnexus/values.yaml -f helm/opsnexus/values-dev.yaml
  helm lint helm/opsnexus -f helm/opsnexus/values.yaml -f helm/opsnexus/values-prod.yaml
  helm template "${RELEASE}" helm/opsnexus -f helm/opsnexus/values.yaml -f helm/opsnexus/values-dev.yaml >/dev/null && echo "PASS: Helm dev template renders"
  helm template "${RELEASE}" helm/opsnexus -f helm/opsnexus/values.yaml -f helm/opsnexus/values-prod.yaml >/dev/null && echo "PASS: Helm prod template renders"
  kubectl -n "${NS}" get deploy,pods,svc,pvc,networkpolicy,pdb,cronjob 2>/dev/null || true
  SA="system:serviceaccount:${NS}:opsnexus-readonly"
  echo "RBAC get pods: $(kubectl auth can-i get pods -n "${NS}" --as="${SA}" || true)"
  echo "RBAC delete pods: $(kubectl auth can-i delete pods -n "${NS}" --as="${SA}" || true)"
  echo "RBAC create secrets: $(kubectl auth can-i create secrets -n "${NS}" --as="${SA}" || true)"
  echo "Running helm test (read-only HTTP probe pod)..."
  helm test "${RELEASE}" -n "${NS}" --timeout 60s || echo "WARN: helm test did not pass (verify v3 release deployed)"
else
  echo "SKIP: helm or kubectl not found"
fi

echo ""
echo "--- [4/6] Argo CD GitOps Reconciliation Check ---"
if command -v kubectl >/dev/null 2>&1; then
  kubectl -n argocd get applications.argoproj.io -o custom-columns=NAME:.metadata.name,SYNC:.status.sync.status,HEALTH:.status.health.status,REV:.status.sync.revision 2>/dev/null || echo "INFO: argocd namespace/apps not found"
fi
echo "Expected dev tag in Git:"
grep -n 'tag:' helm/opsnexus/values-dev.yaml

echo ""
echo "--- [5/6] SQLite Online Backup & Restore Dry-Run ---"
if [[ -f data/opsnexus.db ]]; then
  TMP_BK="$(mktemp -d)"
  trap 'rm -rf "${TMP_BK}"' EXIT
  OPSNEXUS_DB_PATH=data/opsnexus.db OPSNEXUS_BACKUP_DIR="${TMP_BK}" ./scripts/backup-sqlite.sh
  BK_FILE=$(find "${TMP_BK}" -name 'opsnexus-*.db' | head -n 1)
  ./scripts/restore-sqlite.sh "${BK_FILE}" "${TMP_BK}/restored-check.db"
  echo "PASS: Online backup + SHA-256 + restore integrity check succeeded."
else
  echo "INFO: No host ./data/opsnexus.db present (run inside backend pod/container for live PVC backup check)."
fi

echo ""
echo "--- [6/6] Alertmanager & Rollback Workflow Readiness Check ---"
if curl -sf http://127.0.0.1:9093/-/ready >/dev/null 2>&1; then
  echo "PASS: Alertmanager ready at 127.0.0.1:9093"
  curl -sf http://127.0.0.1:9093/api/v2/alerts | head -c 500 || true
  echo ""
else
  echo "INFO: Alertmanager not running on 127.0.0.1:9093"
fi
echo "Rollback workflow file present: $(test -f .github/workflows/rollback.yml && echo yes || echo no)"
echo "OPSNEXUS_GITHUB_DISPATCH_TOKEN set in shell: $(test -n "${OPSNEXUS_GITHUB_DISPATCH_TOKEN:-}" && echo yes || echo no)"
echo ""
echo "Evidence saved to: ${REPORT}"
