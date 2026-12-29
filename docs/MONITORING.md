# Observability, Metrics & Alerting

## Docker Compose Stack (Local / VM)
```bash
docker compose --profile monitoring up -d
```
- **Prometheus**: `http://127.0.0.1:9090` (7-day retention, `mem_limit: 512m`)
- **Alertmanager**: `http://127.0.0.1:9093` (`monitoring/alertmanager/alertmanager.yml`, free local webhook receiver)
- **Grafana**: `http://127.0.0.1:3000` (anonymous sign-up disabled, `mem_limit: 384m`)

> **Important (Security):** `/metrics` requires `OPSNEXUS_METRICS_TOKEN` Bearer auth (or an admin/operator session) and is blocked (`403`) on the frontend Nginx proxy. For Prometheus scraping, configure `authorization.credentials_file` in `monitoring/prometheus/prometheus.yml` with the mounted token secret (or, on an isolated local loopback test only, set `OPSNEXUS_METRICS_ALLOW_PUBLIC=true`).

## Optional Kubernetes-Native Stack (`kube-prometheus-stack`)
Sized for the Rocky Linux 9 K3s VM (8 vCPU, 10 GB RAM, 65 GB storage):
```bash
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm upgrade --install monitoring prometheus-community/kube-prometheus-stack \
  -n monitoring --create-namespace \
  -f monitoring/k3s/kube-prometheus-values.yaml \
  --set grafana.adminPassword="<strong-local-password>"
```
Then enable `serviceMonitor.enabled: true` in `helm/opsnexus/values.yaml` (and attach `serviceMonitor.bearerTokenSecret`).

## Metrics Exposed
- `opsnexus_http_requests_total`, `opsnexus_http_request_duration_seconds`
- `opsnexus_applications_total`, `opsnexus_incidents_open`, `opsnexus_rollback_requests_pending`
- `opsnexus_database_ready`, `opsnexus_database_schema_version`
- `opsnexus_kubernetes_connected` (uses TTL-cached status — never blocks `/metrics`!)
- Standard Python `ProcessCollector` and `GCCollector` metrics.

## Alert Rules (`monitoring/prometheus/alert_rules.yml`)
Includes actionable `runbook` and `dashboard` annotations:
- `OpsNexusBackendDown` (critical)
- `OpsNexusDatabaseNotReady` (critical)
- `OpsNexusHighErrorRate` (>5% 5xx, high)
- `OpsNexusHighLatencyP95` (>1s p95, warning)
- `OpsNexusKubernetesDisconnected` (warning)
- `OpsNexusCriticalIncidentOpen` (critical)
- `OpsNexusPendingRollbackApproval` (warning)
- `OpsNexusPodCrashLooping` (critical — requires `kube-state-metrics`)
- `OpsNexusDeploymentUnavailable` (high — requires `kube-state-metrics`)
- `OpsNexusPvcStoragePressure` (>80% full, warning — requires kubelet volume stats)

## Verification Status
- `/metrics` auth (401 anon, 200 Bearer token, 200 admin session) and cached K8s gauge: **TESTED LOCALLY**.
- v1 Compose Prometheus + Grafana: **TESTED ON K3S VM**.
- v2 Alertmanager container, expanded alert rules, and `kube-prometheus-stack` values: **YAML validated locally; live firing/webhook delivery NOT VERIFIED**.
