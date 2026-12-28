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

## Verification Scripts (Linux VM)

- `./scripts/verify-phase2.sh` — Docker Compose build, non-root UIDs, health/proxy/metrics, SQLite persistence
- `./scripts/verify-phase4.sh` — K3s + Helm deploy, rollout, read-only RBAC boundaries, live probes
- `./scripts/verify-phase5.sh` — Argo CD GitOps sync, health, and drift self-heal check
- `./scripts/verify-phase6.sh` — Optional Prometheus + Grafana live scrape, alert rules & dashboard check

## Documentation

- [Deployment & Rollback Guide](docs/deployment-and-rollback.md)
- [Argo CD GitOps Setup](argocd/README.md)
- [Troubleshooting Runbook](docs/troubleshooting-runbook.md)
- [Interview Demo Scenarios](docs/interview-demo-scenarios.md)

## Security Notes

- Never commit `.env`, API tokens, or `kubeconfig`.
- Kubernetes client is strictly read-only (`GET` only, DNS-1123 validated inputs, zero shell execution).
- Production release transitions and rollbacks require explicit human confirmation.
- Services bind to `127.0.0.1` / `ClusterIP` by default; do not expose Argo CD publicly.

## License

Licensed under the [MIT License](LICENSE).
