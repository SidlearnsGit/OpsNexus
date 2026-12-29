# Kubernetes & Helm Deployment Guide (K3s / Rocky Linux 9)

Canonical deployment source: `helm/opsnexus/`. (Single-file `k8s/all-in-one.yaml` is kept for quick raw demos only.)

## Hardening Included in Helm Chart
- `values.schema.json` enforces valid value types, enums, and PVC sizes.
- `seccompProfile: RuntimeDefault`, `allowPrivilegeEscalation: false`, `capabilities.drop: ["ALL"]`, and `readOnlyRootFilesystem: true` (with bounded `emptyDir` mounts for `/tmp` and Nginx runtime dirs).
- `startupProbe`, `readinessProbe`, and `livenessProbe` on both backend and frontend.
- `checksum/config` annotation triggers rolling restarts on ConfigMap updates.
- `NetworkPolicy` restricts backend ingress to frontend pods and Prometheus monitoring namespace, and allows only DNS + K8s/HTTPS egress.
- `PodDisruptionBudget` created automatically when `frontend.replicas > 1`.
- Optional `ServiceMonitor` for Prometheus Operator (`serviceMonitor.enabled: true`).
- `helm test` pod (`templates/tests/test-health.yaml`) validates `/health/ready` and `/nginx-health`.
- Single backend replica enforced for SQLite WAL safety.

## Local TLS Setup for Production Values (`values-prod.yaml`)
`values-prod.yaml` enables `cookieSecure: "true"` and `hstsEnabled: "true"` **alongside HTTPS Ingress TLS**. Never disable secure cookies in production.

Option A — Locally trusted certificate with `mkcert` (free, zero cloud cost):
```bash
mkcert -install
mkcert -cert-file opsnexus.crt -key-file opsnexus.key opsnexus.local
kubectl create namespace opsnexus-prod
kubectl -n opsnexus-prod create secret tls opsnexus-tls \
  --cert=opsnexus.crt --key=opsnexus.key
```
Option B — `cert-manager` (self-signed ClusterIssuer or Let's Encrypt on public domains).

## Secrets Setup (Never Commit Secrets)
```bash
kubectl -n opsnexus create secret generic opsnexus-secrets \
  --from-literal=OPSNEXUS_METRICS_TOKEN="$(openssl rand -hex 24)" \
  --from-literal=OPSNEXUS_GITHUB_TOKEN="" \
  --from-literal=OPSNEXUS_GITHUB_DISPATCH_TOKEN=""
```

## Deploy & Verify
```bash
helm lint helm/opsnexus -f helm/opsnexus/values-dev.yaml
helm upgrade --install opsnexus-demo helm/opsnexus \
  -n opsnexus --create-namespace \
  -f helm/opsnexus/values.yaml -f helm/opsnexus/values-dev.yaml
helm test opsnexus-demo -n opsnexus
```

## Verification Status
- K3s v1 deployment + read-only RBAC + `metrics-server` (v1 chart): **TESTED ON K3S**.
- v2 Helm templates (`NetworkPolicy`, `PDB`, `ServiceMonitor`, `startupProbe`, `readOnlyRootFilesystem`, `values.schema.json`, TLS `values-prod.yaml`): **YAML/JSON validated locally; `helm lint`/`helm template` and live K3s apply NOT VERIFIED** (Helm/kubectl not installed in local Windows sandbox).
