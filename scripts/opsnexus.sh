#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

usage() {
  cat <<'EOF'
OpsNexus — Unified Operations CLI (Phases 1–6)

Usage: ./scripts/opsnexus.sh <command>

Commands:
  status         Show unified status of Compose, K3s, Argo CD, Prometheus & Grafana
  up-compose     Start OpsNexus via Docker Compose (private 127.0.0.1:8080)
  up-monitoring  Start OpsNexus + Prometheus (:9090) + Grafana (:3000)
  deploy-k8s     Deploy & verify K3s + Helm (Phase 4)
  deploy-gitops  Apply & verify Argo CD GitOps + drift self-heal (Phase 5)
  verify-all     Run every available local/live check across Phases 1–6
  down           Stop Docker Compose services (preserves persistent volumes)
  help           Show this message
EOF
}

cmd_status() {
  echo "================ OpsNexus Unified Status ================"
  echo "--- Docker Compose ---"
  if command -v docker >/dev/null 2>&1; then
    docker compose ps || true
  else
    echo "  docker not installed"
  fi

  echo ""
  echo "--- Endpoints (127.0.0.1) ---"
  for check in \
    "Backend Live:http://127.0.0.1:8000/health/live" \
    "Backend Ready:http://127.0.0.1:8000/health/ready" \
    "Frontend UI:http://127.0.0.1:8080/nginx-health" \
    "Prometheus:http://127.0.0.1:9090/-/ready" \
    "Grafana:http://127.0.0.1:3000/api/health"; do
    LABEL="${check%%:*}"
    URL="${check#*:}"
    if curl -fsS --max-time 2 "${URL}" >/dev/null 2>&1; then
      echo "  [UP]   ${LABEL} (${URL})"
    else
      echo "  [DOWN] ${LABEL} (${URL})"
    fi
  done

  echo ""
  echo "--- Kubernetes / K3s (opsnexus namespace) ---"
  if command -v kubectl >/dev/null 2>&1 && kubectl cluster-info >/dev/null 2>&1; then
    kubectl get nodes || true
    kubectl -n opsnexus get deploy,pods,svc,pvc 2>/dev/null || echo "  namespace 'opsnexus' empty or missing"
    echo ""
    echo "--- Argo CD (argocd namespace) ---"
    kubectl -n argocd get applications 2>/dev/null || echo "  Argo CD not installed or no applications"
  else
    echo "  K3s cluster not reachable"
  fi
  echo "========================================================="
}

cmd_verify_all() {
  echo "==> Running all available OpsNexus checks (Phases 1–6)"

  if [ -x backend/.venv/bin/pytest ]; then
    echo "--- Phase 1: Backend lint & tests ---"
    backend/.venv/bin/ruff check backend
    backend/.venv/bin/pytest backend/tests
  fi

  if [ -d frontend/node_modules ]; then
    echo "--- Phase 1: Frontend lint, tests & build ---"
    npm --prefix frontend run lint
    npm --prefix frontend test
    npm --prefix frontend run build
  fi

  echo "--- Manifests: YAML & Grafana JSON syntax ---"
  python3 -c '
import json, pathlib, yaml
for f in [
    "docker-compose.yml",
    ".github/workflows/ci.yml",
    "k8s/all-in-one.yaml",
    "k8s/secret.example.yaml",
    "argocd/application.yaml",
    "argocd/appproject.yaml",
    "monitoring/prometheus/prometheus.yml",
    "monitoring/prometheus/alert_rules.yml",
    "monitoring/grafana/provisioning/datasources/prometheus.yml",
    "monitoring/grafana/provisioning/dashboards/dashboards.yml",
]:
    list(yaml.safe_load_all(pathlib.Path(f).read_text(encoding="utf-8")))
json.loads(pathlib.Path("monitoring/grafana/dashboards/opsnexus-overview.json").read_text(encoding="utf-8"))
print("  All YAML/JSON manifests OK.")
'

  if command -v helm >/dev/null 2>&1; then
    echo "--- Phase 4: Helm lint & template ---"
    helm lint helm/opsnexus
    helm template opsnexus helm/opsnexus -f helm/opsnexus/values-dev.yaml >/dev/null
    helm template opsnexus helm/opsnexus -f helm/opsnexus/values-prod.yaml >/dev/null
  fi

  echo ""
  cmd_status
}

ACTION="${1:-help}"
case "${ACTION}" in
  status)        cmd_status ;;
  up-compose)    docker compose up -d --wait && cmd_status ;;
  up-monitoring) ./scripts/verify-phase6.sh ;;
  deploy-k8s)    ./scripts/verify-phase4.sh ;;
  deploy-gitops) ./scripts/verify-phase5.sh ;;
  verify-all)    cmd_verify_all ;;
  down)          docker compose --profile monitoring down ;;
  help|-h|--help) usage ;;
  *)
    echo "Unknown command: ${ACTION}" >&2
    usage
    exit 1
    ;;
esac
