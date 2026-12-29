# OpsNexus Installation Guide (Windows, Linux & K3s)

All tools used are **100% free and open source**. No paid subscriptions or cloud accounts are required.

## Prerequisites
- **Local dev**: Python 3.12+, Node.js 22+, Git.
- **Containers**: Docker Engine + Docker Compose v2.
- **Kubernetes (optional)**: K3s (single-node VM: 8 vCPU, 10 GB RAM, 65 GB storage), Helm 3, Argo CD.

## 1. Local Development (No Docker Required)
### Windows (PowerShell)
```powershell
.\scripts\start-windows.ps1
```
### Linux / macOS
```bash
chmod +x scripts/start-local.sh
./scripts/start-local.sh
```
Open `http://127.0.0.1:5173` and complete the initial admin setup screen.

## 2. Docker Compose (with Optional Monitoring)
```bash
cp .env.example .env
# Edit .env — set a strong GRAFANA_ADMIN_PASSWORD and optional OPSNEXUS_METRICS_TOKEN
docker compose up -d --build
# Optional Prometheus + Alertmanager + Grafana:
docker compose --profile monitoring up -d
```
Endpoints (bound to `127.0.0.1` by default):
- Frontend UI: `http://127.0.0.1:8080`
- Backend Health: `http://127.0.0.1:8000/health/ready`
- Prometheus: `http://127.0.0.1:9090`
- Alertmanager: `http://127.0.0.1:9093`
- Grafana: `http://127.0.0.1:3000`

Stop everything:
```bash
docker compose --profile monitoring down
```

## 3. Rocky Linux 9 + K3s + Helm + Argo CD
See [KUBERNETES_DEPLOYMENT.md](KUBERNETES_DEPLOYMENT.md) and [GITOPS_WORKFLOW.md](GITOPS_WORKFLOW.md).

## Key Environment Variables
See [.env.example](../.env.example) for the full documented list (zero hardcoded secrets).
