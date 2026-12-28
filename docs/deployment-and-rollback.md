# Deployment & Rollback Guide

This guide covers deploying **OpsNexus** on any Linux VM (target: 8 vCPU, 10GB RAM, 65GB disk) or laptop using only free, open-source tools.

## Option A: Local Development (No Docker Required)

```bash
# 1. Backend
cd backend
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000

# 2. Frontend (separate terminal)
cd frontend
npm install
npm run dev
```

Open `http://127.0.0.1:5173`. On first run, create the administrator account via the **Initial Admin Setup** screen.

## Option B: Docker Compose (Single-Command Hosting)

```bash
cp .env.example .env
# Edit .env if needed (never commit .env!)

# Core platform only (low RAM)
docker compose up --build -d

# With optional Prometheus + Grafana monitoring
docker compose --profile monitoring up --build -d
```

Private endpoints (bound to `127.0.0.1` by default):
- OpsNexus UI: `http://127.0.0.1:8080`
- Backend API Docs: `http://127.0.0.1:8000/docs`
- Prometheus (if enabled): `http://127.0.0.1:9090`
- Grafana (if enabled): `http://127.0.0.1:3000`

Stop cleanly (preserving SQLite volume):

```bash
docker compose down
```

## Option C: K3s + Helm Deployment

### 1. Install K3s (free, lightweight Kubernetes)

```bash
curl -sfL https://get.k3s.io | sh -
mkdir -p ~/.kube
sudo cp /etc/rancher/k3s/k3s.yaml ~/.kube/config
sudo chown $(id -u):$(id -g) ~/.kube/config
chmod 600 ~/.kube/config
```

### 2. Validate Helm Templates Before Deploying

```bash
helm lint helm/opsnexus
helm template opsnexus helm/opsnexus -f helm/opsnexus/values-dev.yaml
```

### 3. Deploy to Namespace `opsnexus`

```bash
kubectl create namespace opsnexus --dry-run=client -o yaml | kubectl apply -f -

# Optional: bootstrap admin via K8s Secret instead of interactive UI setup
kubectl -n opsnexus create secret generic opsnexus-secrets \
  --from-literal=OPSNEXUS_ADMIN_EMAIL=admin@opsnexus.local \
  --from-literal=OPSNEXUS_ADMIN_NAME="Platform Admin" \
  --from-literal=OPSNEXUS_ADMIN_PASSWORD='<strong-password>'

helm upgrade --install opsnexus helm/opsnexus \
  --namespace opsnexus \
  -f helm/opsnexus/values.yaml \
  -f helm/opsnexus/values-dev.yaml \
  --set backend.image.repository=docker.io/vensid007/opsnexus-backend \
  --set frontend.image.repository=docker.io/vensid007/opsnexus-frontend \
  --set backend.image.tag=<tag> \
  --set frontend.image.tag=<tag>
```

Access privately:

```bash
kubectl -n opsnexus port-forward svc/opsnexus-frontend 8080:80
```

## Docker Hub Registry & Private Repositories

OpsNexus publishes images to Docker Hub (`docker.io/vensid007/opsnexus-backend` and `docker.io/vensid007/opsnexus-frontend`).
- Add `DOCKERHUB_USERNAME` (`vensid007`) and `DOCKERHUB_TOKEN` (Docker Hub Personal Access Token) as GitHub Actions secrets in `SidlearnsGit/OpsNexus`.
- For private Docker Hub repos, create a `docker-registry` pull secret in namespace `opsnexus` and reference it under `imagePullSecrets` in `helm/opsnexus/values.yaml`.

## Rollback Procedures

### Helm Rollback

```bash
helm -n opsnexus history opsnexus
helm -n opsnexus rollback opsnexus <revision>
kubectl -n opsnexus rollout status deploy/opsnexus-backend
kubectl -n opsnexus rollout status deploy/opsnexus-frontend
```

### Argo CD GitOps Rollback

See [argocd/README.md](../argocd/README.md): revert the bad commit in Git and push so Argo CD reconciles automatically.
