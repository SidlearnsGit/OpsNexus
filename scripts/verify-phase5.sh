#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

ARGOCD_NS="${ARGOCD_NS:-argocd}"
APP_NAME="${APP_NAME:-opsnexus-demo}"
APP_NS="${APP_NS:-opsnexus}"

echo "==> 1. Checking kubectl and Argo CD installation"
if ! command -v kubectl >/dev/null 2>&1; then
  echo "ERROR: 'kubectl' not found. Install K3s first (see docs/deployment-and-rollback.md)." >&2
  exit 1
fi
if ! kubectl get namespace "${ARGOCD_NS}" >/dev/null 2>&1; then
  echo "ERROR: Namespace '${ARGOCD_NS}' not found. Install Argo CD first (see argocd/README.md)." >&2
  exit 1
fi
kubectl -n "${ARGOCD_NS}" rollout status deploy/argocd-server --timeout=120s

echo "==> 2. Confirming Argo CD stays private (ClusterIP)"
SVC_TYPE=$(kubectl -n "${ARGOCD_NS}" get svc argocd-server -o jsonpath='{.spec.type}')
echo "    argocd-server service type: ${SVC_TYPE}"
test "${SVC_TYPE}" = "ClusterIP"

echo "==> 3. Applying least-privilege AppProject & Application"
kubectl apply -f argocd/appproject.yaml
kubectl apply -f argocd/application.yaml

echo "==> 4. Waiting for Argo CD sync & health (up to 180s)"
for _ in $(seq 1 36); do
  SYNC=$(kubectl -n "${ARGOCD_NS}" get application "${APP_NAME}" -o jsonpath='{.status.sync.status}' 2>/dev/null || echo "Unknown")
  HEALTH=$(kubectl -n "${ARGOCD_NS}" get application "${APP_NAME}" -o jsonpath='{.status.health.status}' 2>/dev/null || echo "Unknown")
  echo "    status: sync=${SYNC} health=${HEALTH}"
  if [ "${SYNC}" = "Synced" ] && [ "${HEALTH}" = "Healthy" ]; then
    break
  fi
  sleep 5
done
test "${SYNC}" = "Synced"
test "${HEALTH}" = "Healthy"

echo "==> 5. Testing configuration drift detection & self-healing"
kubectl -n "${APP_NS}" scale "deploy/${APP_NAME}-frontend" --replicas=3
REPLICAS="3"
for _ in $(seq 1 12); do
  sleep 5
  REPLICAS=$(kubectl -n "${APP_NS}" get "deploy/${APP_NAME}-frontend" -o jsonpath='{.spec.replicas}')
  echo "    frontend replicas: ${REPLICAS} (waiting for self-heal to 1)"
  if [ "${REPLICAS}" = "1" ]; then
    break
  fi
done
test "${REPLICAS}" = "1"

echo "==> Phase 5 Argo CD GitOps verification PASSED!"
echo "    Access Argo CD privately via:"
echo "      kubectl -n ${ARGOCD_NS} port-forward svc/argocd-server 8443:443"
