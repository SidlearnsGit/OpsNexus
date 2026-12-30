#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

NAMESPACE="${NAMESPACE:-opsnexus}"
RELEASE="${RELEASE:-opsnexus}"
IMAGE_TAG="${IMAGE_TAG:-latest}"
VALUES_FILE="${VALUES_FILE:-helm/opsnexus/values-dev.yaml}"

echo "==> 1. Checking kubectl, helm, and K3s connectivity"
if ! command -v kubectl >/dev/null 2>&1; then
  echo "ERROR: 'kubectl' not found. Install K3s first: curl -sfL https://get.k3s.io | sh -" >&2
  exit 1
fi
if ! command -v helm >/dev/null 2>&1; then
  echo "ERROR: 'helm' not found. Install Helm first: curl -fsSL https://raw.githubusercontent.com/helm/helm/main/scripts/get-helm-3 | bash" >&2
  exit 1
fi
if ! kubectl cluster-info >/dev/null 2>&1; then
  echo "ERROR: Cannot reach Kubernetes cluster. Check K3s status and ~/.kube/config:" >&2
  echo "  mkdir -p ~/.kube && sudo cp /etc/rancher/k3s/k3s.yaml ~/.kube/config" >&2
  echo "  sudo chown \$(id -u):\$(id -g) ~/.kube/config && chmod 600 ~/.kube/config" >&2
  exit 1
fi

echo "==> 2. Validating Helm chart & rendered templates"
helm lint helm/opsnexus
helm template "${RELEASE}" helm/opsnexus -f helm/opsnexus/values.yaml -f "${VALUES_FILE}" >/dev/null

echo "==> 3. Ensuring namespace '${NAMESPACE}' exists"
kubectl create namespace "${NAMESPACE}" --dry-run=client -o yaml | kubectl apply -f -

echo "==> 4. Deploying OpsNexus with Helm (image tag: ${IMAGE_TAG})"
helm upgrade --install "${RELEASE}" helm/opsnexus \
  --namespace "${NAMESPACE}" \
  -f helm/opsnexus/values.yaml \
  -f "${VALUES_FILE}" \
  --set backend.image.tag="${IMAGE_TAG}" \
  --set frontend.image.tag="${IMAGE_TAG}" \
  --wait --timeout 180s

echo "==> 5. Checking rollout status & core resources"
kubectl -n "${NAMESPACE}" rollout status "deploy/${RELEASE}-backend" --timeout=120s
kubectl -n "${NAMESPACE}" rollout status "deploy/${RELEASE}-frontend" --timeout=120s
kubectl -n "${NAMESPACE}" get pods,svc,pvc,configmap,sa,role,rolebinding

echo "==> 6. Verifying read-only RBAC boundaries"
SA="system:serviceaccount:${NAMESPACE}:opsnexus-readonly"
test "$(kubectl auth can-i get pods -n "${NAMESPACE}" --as="${SA}")" = "yes"
test "$(kubectl auth can-i get deployments -n "${NAMESPACE}" --as="${SA}")" = "yes"
test "$(kubectl auth can-i delete pods -n "${NAMESPACE}" --as="${SA}" || true)" = "no"
test "$(kubectl auth can-i create secrets -n "${NAMESPACE}" --as="${SA}" || true)" = "no"
echo "    RBAC read-only verification PASSED."

echo "==> 7. Probing live endpoints via temporary port-forward"
kubectl -n "${NAMESPACE}" port-forward "svc/${RELEASE}-frontend" 18080:80 >/tmp/opsnexus-pf-fe.log 2>&1 &
PF_FE=$!
kubectl -n "${NAMESPACE}" port-forward "svc/${RELEASE}-backend" 18000:8000 >/tmp/opsnexus-pf-be.log 2>&1 &
PF_BE=$!
trap 'kill "${PF_FE}" "${PF_BE}" >/dev/null 2>&1 || true' EXIT

sleep 3
curl -fsS http://127.0.0.1:18000/health/live | grep -q '"alive"'
curl -fsS http://127.0.0.1:18000/health/ready | grep -q '"ok"'
curl -fsS http://127.0.0.1:18080/nginx-health | grep -q 'ok'
curl -fsS http://127.0.0.1:18080/api/v1/auth/status | grep -q 'authenticated'
FE_METRICS_CODE=$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:18080/metrics)
test "${FE_METRICS_CODE}" = "403"
BE_METRICS_CODE=$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:18000/metrics)
test "${BE_METRICS_CODE}" = "401"
echo "    Public /metrics blocked (${FE_METRICS_CODE}); unauthenticated backend /metrics rejected (${BE_METRICS_CODE})."

echo "==> Phase 4 K3s + Helm verification PASSED!"
echo "    Access UI privately with:"
echo "      kubectl -n ${NAMESPACE} port-forward svc/${RELEASE}-frontend 8080:80"
echo "    Then open http://127.0.0.1:8080 (Kubernetes tab should show Connected in_cluster)."
