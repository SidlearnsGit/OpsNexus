# OpsNexus Architecture

**Tagline:** Build. Deploy. Monitor. Recover.

## System Overview
```text
Developer Git Push
  -> GitHub Actions (ruff, pytest+cov, Bandit, pip-audit, eslint, vitest, Hadolint, ShellCheck, Helm)
  -> Build Single Immutable Image (sha-<7>) -> Trivy Scan -> Syft SBOM -> Docker Hub
  -> GitOps Dev Promotion (values-dev.yaml [skip ci])
  -> Argo CD (auto-sync dev; manual sync + Prune=false prod)
  -> K3s Cluster (Rocky Linux 9, read-only RBAC, NetworkPolicy, RuntimeDefault seccomp)
  -> OpsNexus Frontend (React/TS/Nginx) + Backend (FastAPI + SQLite WAL + JSON logs)
  -> Prometheus + Alertmanager + Grafana (internal-only protected /metrics)
```

## Components & Responsibilities
- **Frontend (`frontend/`)**: React 18 + TypeScript + Vite SPA served by unprivileged Nginx (`UID 101`, port `8080`). Double-submit CSRF header attached automatically on mutations. Public `/metrics` blocked (`403`).
- **Backend (`backend/`)**: Python FastAPI (`UID 10001`, port `8000`). Enforces RBAC (`admin`, `operator`, `viewer`), centralized release/rollback policies, separation of duties, CSRF, rate limiting, structured JSON logs with `request_id`/`correlation_id`, persistent `audit_logs`, TTL-cached read-only Kubernetes API client, optional read-only GitHub Actions API client, and narrowly scoped rollback workflow dispatch.
- **Database**: SQLite in WAL mode with versioned migrations (`v1`–`v3`), `BEGIN IMMEDIATE` write locking for race-free setup, online backup/restore with SHA-256 verification. Single backend writer replica enforced.
- **Kubernetes & GitOps**: Canonical Helm chart (`helm/opsnexus/`) with `values.schema.json`, `NetworkPolicy`, `PDB`, optional `ServiceMonitor`, `helm test` hook, and restricted Argo CD `AppProject`.
- **Observability**: Protected `/metrics` endpoint scraped by Prometheus with Alertmanager local webhook receiver and Grafana dashboard.

## Security Boundaries
1. OpsNexus backend has **read-only** Kubernetes RBAC (`get`, `list`, `watch` on `pods`, `services`, `deployments`, `pods/log`, `metrics.k8s.io`).
2. Rollback approval **never** executes arbitrary shell commands or mutates Kubernetes directly; it proposes a controlled GitOps workflow (`rollback.yml`) and waits for verified completion.
3. Secrets stay outside Git (`.env` / K8s `Secret`).
4. Metrics stay internal (`OPSNEXUS_METRICS_TOKEN` or operator/admin session).
