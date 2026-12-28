# OpsNexus

**Build. Deploy. Monitor. Recover.**

A portfolio-ready, cloud-native DevOps & Kubernetes Operations platform built strictly with **free and open-source tools** (zero paid services or cloud subscriptions). Designed to run on a local laptop or Linux VM (8 vCPU, 10GB RAM, 65GB storage).

## Architecture

```mermaid
flowchart LR
  User["Browser (Private Access)"] --> Nginx["Frontend (React + TS / Nginx :8080)"]
  Nginx --> API["Backend (FastAPI :8000)"]
  API --> DB["SQLite (Persistent Volume)"]
  API -->|"Read-Only RBAC (GET only)"| K8s["K3s Kubernetes API"]
  Prom["Prometheus (Optional)"] -->|"/metrics"| API
  Graf["Grafana (Optional)"] --> Prom
  GitHub["GitHub Actions CI"] -->|"Lint / Test / Trivy"| DockerHub["Docker Hub (vensid007)"]
  Argo["Argo CD (GitOps)"] -->|"Helm Sync"| K8s
```

## Core Features

- **Authentication & RBAC:** Scrypt password hashing, server-side opaque sessions (`HttpOnly`, SHA-256 hashed in SQLite), first-run interactive Admin Setup (zero hardcoded passwords), `admin` / `operator` / `viewer` roles.
- **Dashboard:** Live counts of applications, deployment health, open incidents by severity, pending rollbacks, and Kubernetes API connectivity.
- **Application Management:** Register/update/remove services with environment, namespace, version, container image, repo/health URLs, and owner team.
- **Release Management & Human Approval:** Track release history, enforce explicit confirmation for production changes, and manage a rollback request queue requiring human approval and decision notes.
- **Incident Management:** Create/filter/update incidents, assign severity & affected service, record resolution summaries, and append timestamped investigation notes.
- **Kubernetes Integration (Read-Only):** Inspect Deployments, Pods, Services, capped container logs, and resource metrics via `in_cluster` ServiceAccount or `kubeconfig`. Reports honest disconnected state when no cluster is attached (no mock data).
- **Monitoring:** `/health/live`, `/health/ready`, Prometheus `/metrics`, alert rules, and a ready-to-import Grafana dashboard (optional Compose profile for low-RAM hosts).

## Quick Start (Local Development)

### Prerequisites
- Python 3.11+
- Node.js 20+

### 1. Backend
```bash
cd backend
python -m venv .venv
# Windows:
.venv\Scripts\Activate.ps1
# Linux/macOS:
# source .venv/bin/activate
pip install -r requirements-dev.txt
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

### 2. Frontend
```bash
cd frontend
npm install
npm run dev
```

Open **http://127.0.0.1:5173** and complete the **Initial Admin Setup** screen.

## Quick Start (Docker Compose)

```bash
cp .env.example .env
docker compose up --build -d
# Optional monitoring (Prometheus + Grafana):
docker compose --profile monitoring up --build -d
```

UI: `http://127.0.0.1:8080` (private loopback binding by default).

## Hosting on Another Computer / Linux VM

1. Clone this repository from GitHub (`git clone https://github.com/SidlearnsGit/OpsNexus`).
2. Copy `.env.example` to `.env` (never commit `.env` or kubeconfig).
3. Choose your deployment mode in [docs/deployment-and-rollback.md](docs/deployment-and-rollback.md):
   - Local dev (`uvicorn` + `vite`)
   - Docker Compose (with or without `--profile monitoring`)
   - K3s + Helm (`helm/opsnexus`)
   - Argo CD GitOps (`argocd/application.yaml`)

## Verification Commands

```bash
# Backend
backend/.venv/Scripts/ruff.exe check backend
backend/.venv/Scripts/pytest.exe backend/tests

# Frontend
npm --prefix frontend run lint
npm --prefix frontend test
npm --prefix frontend run build

# Helm (on hosts with Helm installed)
helm lint helm/opsnexus
helm template opsnexus helm/opsnexus -f helm/opsnexus/values-dev.yaml
```

## GitHub Actions & Docker Hub Setup

To enable automated image publishing on push in `SidlearnsGit/OpsNexus`, add these repository secrets under **Settings → Secrets and variables → Actions**:
- `DOCKERHUB_USERNAME`: `vensid007`
- `DOCKERHUB_TOKEN`: a free Docker Hub Personal Access Token (Read & Write scope)

## One-Place Control (`scripts/opsnexus.sh`)

All 6 phases are integrated under a single unified helper script for Linux/macOS/Git Bash:

```bash
./scripts/opsnexus.sh status         # Unified status: Compose, endpoints, K3s, Argo CD
./scripts/opsnexus.sh up-compose     # Start core app (127.0.0.1:8080)
./scripts/opsnexus.sh up-monitoring  # Start app + Prometheus (:9090) + Grafana (:3000)
./scripts/opsnexus.sh deploy-k8s     # Deploy & verify K3s + Helm (Phase 4)
./scripts/opsnexus.sh deploy-gitops  # Deploy & verify Argo CD GitOps + drift self-heal (Phase 5)
./scripts/opsnexus.sh verify-all     # Run all available checks across Phases 1–6
./scripts/opsnexus.sh down           # Stop Compose services (keeps persistent volumes)
```

## Phase Integration Overview

| Phase | Capability | Location |
|---|---|---|
| **1. App & Auth** | React + TS UI, FastAPI API, SQLite, scrypt auth, sessions, tests | `frontend/`, `backend/` |
| **2. Containers** | Multi-stage non-root Dockerfiles + Compose + optional monitoring | `backend/Dockerfile`, `frontend/Dockerfile`, `docker-compose.yml` |
| **3. CI/CD** | Lint, test, `pip-audit`, `npm audit`, `helm lint`, Trivy, Docker Hub push | `.github/workflows/ci.yml` |
| **4. K3s + Helm** | Namespace, PVC, ConfigMap, Secrets, probes, read-only RBAC, Helm chart | `k8s/`, `helm/opsnexus/` |
| **5. GitOps** | Least-privilege Argo CD `AppProject` & `Application` (private ClusterIP) | `argocd/` |
| **6. Observability** | Prometheus scrape/alerts, Grafana dashboard, runbooks & demo guide | `monitoring/`, `docs/` |

## Verification Scripts (Linux VM)

- `./scripts/verify-phase2.sh` — Docker Compose build, non-root UIDs, health/proxy/metrics, SQLite persistence
- `./scripts/verify-phase4.sh` — K3s + Helm deploy, rollout, read-only RBAC boundaries, live probes
- `./scripts/verify-phase5.sh` — Argo CD GitOps sync, health, and drift self-heal check
- `./scripts/verify-phase6.sh` — Optional Prometheus + Grafana live scrape, alert rules & dashboard check

## Documentation

- [Issues & Resolutions Log](docs/issues-and-resolutions.md)
- [Deployment & Rollback Guide](docs/deployment-and-rollback.md)
- [Argo CD GitOps Setup](argocd/README.md)
- [Troubleshooting Runbook](docs/troubleshooting-runbook.md)
- [Interview Demo Scenarios](docs/interview-demo-scenarios.md)

## Known Issues & Worked Resolutions

Full details live in [docs/issues-and-resolutions.md](docs/issues-and-resolutions.md). Summary of key issues resolved during delivery:

| Phase | Issue | Resolution |
|---|---|---|
| **1. App & Tooling** | Ruff `E501` line lengths; ESLint 9 `--ext` removed; npm 12 `--` flag | Wrapped lines; switched lint to `eslint .`; invoked Vite directly outside sandbox |
| **2. Docker** | Nginx `envsubst` failed under `read_only: true` | Added non-root `uid=101` tmpfs on `/etc/nginx/conf.d` (plus `/tmp`, cache, run) |
| **2. VM Network** | Intermittent TLS resets on VMware NAT (`dockerVM`) | Sequential pulls / CI image pulls, clock check (`date -u`), MTU `1400` option |
| **3. CI Security** | `react-router` high-severity `npm audit`; Trivy `@0.28.0` removed | Upgraded `react-router-dom` to `^7.18.8`; migrated to `trivy-action@v0.36.0` |
| **3. Docker Hub** | `401 insufficient scopes`; archived `nginxinc/nginx-unprivileged` CVEs | Used Read & Write PAT + public repos; switched to `nginx/nginx-unprivileged:alpine` + `apk upgrade` |
| **3. CI Hygiene** | Shared Buildx cache scope & unvalidated YAML/JSON | Added `workflow_dispatch`, scoped GHA caches, `env:` safety, and PyYAML/JSON checks |
| **Git** | `non-fast-forward` push rejection on `master`; transient push reset | Merged `origin/master` (`--allow-unrelated-histories`), kept `README.md` + `LICENSE`; retried push |
| **4. K3s / Helm** | Stale ConfigMap pods; silent `verify-phase4.sh` exit; `can-i` exit code | Added `checksum/config` annotation, aligned prod tag, explicit prerequisite checks & `\|\| true` |
| **5. Argo CD** | `project: default` mismatch; K3s `DiskPressure` at 93% `/` | Bound `project: opsnexus`; pruned Docker cache (→ 53% `/`), restarted K3s, waited for Redis/controller |
| **6. Monitoring** | Prometheus first-scrape race (`9.6s` vs `15s` interval) | Added 45s wait loop for `"health":"up"` in `scripts/verify-phase6.sh` |

## Security Notes

- Never commit `.env`, API tokens, or `kubeconfig`.
- Kubernetes client is strictly read-only (`GET` only, DNS-1123 validated inputs, zero shell execution).
- Production release transitions and rollbacks require explicit human confirmation.
- Services bind to `127.0.0.1` / `ClusterIP` by default; do not expose Argo CD publicly.

## License

Licensed under the [MIT License](LICENSE).
