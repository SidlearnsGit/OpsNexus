# OpsNexus — Complete Project Guide

**Tagline:** *Build. Deploy. Monitor. Recover.*  
**Author & Maintainer:** Sridhar Nadhannagaru ([SidlearnsGit](https://github.com/SidlearnsGit))  
**Repository:** https://github.com/SidlearnsGit/OpsNexus  
**Container Images (Docker Hub):** `docker.io/vensid007/opsnexus-backend` & `docker.io/vensid007/opsnexus-frontend`

This guide explains **everything about OpsNexus** in plain, easy-to-follow language so anyone who downloads or clones this repository can understand how it works, run it anywhere with zero paid cloud services, learn real-world DevOps/SRE practices from it, and prepare confidently for interviews.

---

## 1. What Is OpsNexus?

**OpsNexus** is a self-contained, open-source **DevOps & Kubernetes Operations Platform** that brings the entire software delivery lifecycle into one clean web application and repository:

1. **Build** — Full-stack web app (React + TypeScript frontend, Python + FastAPI backend, SQLite database) tested and scanned automatically in GitHub Actions.
2. **Deploy** — Multi-stage non-root Docker containers, Docker Compose, reusable Helm chart on K3s (lightweight Kubernetes), and GitOps automation with Argo CD.
3. **Monitor** — Health endpoints, Prometheus-compatible metrics, alert rules, a provisioned Grafana dashboard, and live read-only Kubernetes CPU/memory metrics.
4. **Recover** — Human-approved release rollback queue, incident management with timestamped investigation notes, and tested failure/recovery runbooks.

---

## 2. Objective & Scope

### Objective
- Provide a **real, working, portfolio-ready** cloud-native DevOps platform — **no mock implementations** for core features.
- Run completely free using **zero paid subscriptions, APIs, or cloud resources**.
- Work anywhere: a **Windows laptop**, **macOS**, a **Linux desktop/server**, or a small **local VM** (tested on Rocky Linux 9, 8 vCPU, 7.5–10GB RAM, 44–65GB disk).

### In Scope
- Secure authentication (`scrypt` password hashing, server-side opaque sessions in SQLite, role-based access control: `admin`, `operator`, `viewer`).
- Application registry, release history, and human-approved rollback requests.
- Incident tracking with severity levels, status workflow, resolution summary, and investigation notes.
- Real **read-only Kubernetes API integration** (`in_cluster` ServiceAccount or `kubeconfig`) with honest disconnected status when no cluster is attached.
- Automated CI/CD with linting, unit tests, dependency audits, Helm validation, Trivy container scanning, and Docker Hub publishing.
- Full local containerization, K3s/Helm packaging, Argo CD GitOps, optional Prometheus + Grafana monitoring, and troubleshooting runbooks.

### Deliberately Out of Scope (to stay simple & free)
- Multi-region HA databases or paid managed cloud services (SQLite on a persistent volume keeps hosting effortless).
- Unsupervised automated rollbacks/mutations in Kubernetes (all cluster mutations stay in Git/Argo CD or require explicit human approval).
- Public internet exposure (services bind privately to `127.0.0.1` or `ClusterIP` by default).

---

## 3. Real-World Use Cases

- **Learning & Portfolio Showcase:** Demonstrates the complete path from writing code to running GitOps-managed Kubernetes workloads with monitoring and incident response.
- **Small Team / Homelab Control Panel:** Register internal services, track deployed versions/images, log outages, and inspect K3s pods/logs without installing heavy enterprise suites.
- **Safe SRE Failure Drills:** Practice diagnosing `CrashLoopBackOff`, `ImagePullBackOff`, failed readiness probes, `DiskPressure`, `firewalld` blocks, and GitOps drift in an isolated local cluster.
- **Interview Walkthroughs:** One single repo covering React, FastAPI, SQLite, Docker, GitHub Actions, Trivy, Docker Hub, K3s, Helm, RBAC, Argo CD, Prometheus, and Grafana.

---

## 4. What the Application Does (Page-by-Page)

| Page / Feature | What You Can Do |
|---|---|
| **Landing / Login** | Animated cosmic aurora UI (Orbital Core logo, twinkling starfield, comets every 2–3s, backlit dual teal/cyan halo, icon-only Pause/Play toggle & `prefers-reduced-motion`). On a fresh database, shows **Initial Admin Setup** so zero hardcoded passwords ever exist. |
| **Dashboard** | Live KPI counts (registered apps, healthy deployments, open incidents, pending rollbacks, Kubernetes connection status), registered apps table, recent incidents, and recent releases. |
| **Applications** | Register, inspect, update status/version, and delete services with environment (`development` / `staging` / `production`), K8s namespace, image reference, repo/health URLs, and owner team. |
| **Releases** | Record releases with commit SHA and rollout status. Production status changes require explicit confirmation. Request rollbacks and process them through the **Rollback Approval Queue** (requires role `operator`/`admin`, decision note, and explicit confirmation checkbox). |
| **Incidents** | Log incidents with severity (`critical` / `high` / `medium` / `low`), link to an affected application, filter by status, add timestamped investigation notes, transition states (`open → investigating → mitigated → resolved`), and record resolutions. |
| **Kubernetes (Read-Only)** | Select a namespace and inspect live **Deployments**, **Pods** (plus capped container log viewer), **Services**, and **Resource Metrics** (`metrics.k8s.io/v1beta1`). Never executes shell commands and only uses HTTP `GET`. When no cluster is attached, displays an honest *disconnected* banner instead of fake data. |
| **Health & Metrics** | `GET /health/live` (liveness), `GET /health/ready` (checks SQLite `SELECT 1`), and `GET /metrics` (Prometheus exposition format). |

---

## 5. Architecture & Tech Stack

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

| Layer | Technology (Free / Open-Source) | Why It Was Chosen |
|---|---|---|
| **Frontend** | React 18, TypeScript, Vite, React Router v7, Vitest, ESLint | Fast builds, strict typing, clean SPA, tiny runtime bundle (~233 kB JS) |
| **Backend** | Python 3.12+, FastAPI, Pydantic v2, httpx, PyYAML, `prometheus-client` | Fast async API, automatic Swagger docs (`/docs`), strict input validation, zero heavy dependencies |
| **Database** | SQLite (WAL mode, foreign keys) | Zero external DB server needed; runs on any laptop or single PVC |
| **Auth** | Python stdlib `hashlib.scrypt` + SHA-256 hashed opaque DB sessions | Memory-hard hashing, zero C-extension issues, real server-side logout revocation |
| **Containers** | Docker (multi-stage, non-root UID `10001` & `101`, `read_only` rootfs) | Small attack surface, reproducible builds, easy portability |
| **CI/CD** | GitHub Actions, `ruff`, `pytest`, `pip-audit`, `npm audit`, `helm lint`, Trivy `v0.36.0` | Automated quality & security gates on every push/PR |
| **Registry** | Docker Hub (`docker.io/vensid007/opsnexus-*`) | Free public repositories, versioned `sha-*` and `latest` tags |
| **Kubernetes** | K3s + Helm 3 | Lightweight production-like Kubernetes fitting comfortably on a single laptop/VM |
| **GitOps** | Argo CD (private `ClusterIP` + least-privilege `AppProject`) | Git as single source of truth with drift detection & self-healing |
| **Monitoring** | Prometheus + Grafana (optional Compose profile) | Ready-to-run scraping, 4 availability alerts, 10-panel overview dashboard |

---

## 6. Repository Structure (Implementation Map)

```text
OpsNexus/
├── backend/
│   ├── app/
│   │   ├── main.py              # FastAPI app factory, CORS, security headers, health & /metrics
│   │   ├── config.py            # Environment-variable-only settings (no hardcoded secrets)
│   │   ├── db.py                # SQLite schema (users, sessions, applications, releases, rollbacks, incidents, notes)
│   │   ├── security.py          # scrypt password hashing + opaque session token helpers
│   │   ├── schemas.py           # Strict Pydantic validation (DNS-1123, URLs, image refs, commit SHA)
│   │   ├── deps.py              # Auth & RBAC dependencies (admin / operator / viewer)
│   │   ├── services/
│   │   │   ├── k8s.py           # Read-only K8s HTTP client (in-cluster or kubeconfig; GET only)
│   │   │   └── metrics.py       # Dedicated Prometheus registry & DB-derived gauges
│   │   └── routers/             # auth, dashboard, applications, releases, incidents, kubernetes
│   ├── tests/                   # 8 comprehensive pytest integration tests
│   ├── Dockerfile               # Multi-stage python:3.12-slim, non-root UID 10001
│   └── pyproject.toml           # ruff & pytest config
├── frontend/
│   ├── public/favicon.svg       # Orbital Core browser favicon
│   ├── src/
│   │   ├── assets/              # Generated login-bg.jpg (cosmic aurora) & dashboard-bg.jpg (twilight horizon)
│   │   ├── components/          # Layout, ProtectedRoute, StatusBadge, OpsNexusLogo, AuroraStarsCanvas
│   │   ├── context/AuthContext.tsx
│   │   ├── pages/               # LoginPage, DashboardPage, ApplicationsPage, ReleasesPage, IncidentsPage, KubernetesPage
│   │   ├── test/                # 3 Vitest suites (4 tests) + jsdom canvas stub
│   │   └── index.css            # Glassmorphic theme, wave illusion, backlit halos, reduced-motion rules
│   ├── nginx.conf               # Dynamic BACKEND_HOST reverse proxy template + security headers
│   └── Dockerfile               # Multi-stage node:22-alpine -> nginx/nginx-unprivileged:alpine (UID 101)
├── docker-compose.yml           # Core stack + optional --profile monitoring (Prometheus + Grafana)
├── .github/workflows/ci.yml     # Lint, test, audits, YAML/JSON/Helm validation, Trivy, Docker Hub push
├── k8s/                         # Standalone raw K3s manifests + secret example
├── helm/opsnexus/               # Reusable Helm chart (values, values-dev, values-prod, checksum/config rollout)
├── argocd/                      # Least-privilege AppProject, Application (selfHeal), setup & rollback guide
├── monitoring/                  # Prometheus config, 4 alert rules, Grafana provisioning & 10-panel dashboard
├── scripts/
│   ├── start-windows.ps1        # One-command portable launcher for Windows (auto Docker or local Python/Node)
│   ├── start-local.sh           # One-command portable launcher for Linux/macOS (auto Docker or local Python/Node)
│   ├── opsnexus.sh              # Unified status & operations CLI across Phases 1–6
│   └── verify-phase{2,4,5,6}.sh # Individual automated phase verification scripts
├── docs/
│   ├── PROJECT_GUIDE.md         # This complete handbook
│   ├── deployment-and-rollback.md
│   ├── troubleshooting-runbook.md
│   ├── issues-and-resolutions.md # Factual log of all 20 real issues & worked fixes
│   └── interview-demo-scenarios.md
├── .env.example                 # Safe configuration template (never commit real .env!)
└── README.md                    # Quick-start overview
```

---

## 7. Run Anywhere (Zero Hosting, Zero Maintenance)

You can run OpsNexus on **any laptop or server** — with or without Docker, with or without Kubernetes.

### Option 1: Windows Laptop (One Command — Auto-Detects Docker or Local Mode)

Prerequisites: **either** Docker Desktop **or** Python 3.11+ & Node.js 20+.

```powershell
git clone https://github.com/SidlearnsGit/OpsNexus
cd OpsNexus

# Start (automatically uses Docker Desktop if running, otherwise local Python + Node)
.\scripts\start-windows.ps1

# Force local mode (no Docker needed)
.\scripts\start-windows.ps1 -Mode local

# Start with Prometheus + Grafana (requires Docker Desktop)
.\scripts\start-windows.ps1 -Mode docker -Monitoring

# Stop everything cleanly (keeps your saved data)
.\scripts\start-windows.ps1 -Stop
```

- Local mode UI: **http://127.0.0.1:5173**
- Docker mode UI: **http://127.0.0.1:8080**
- API Docs: **http://127.0.0.1:8000/docs**

### Option 2: Linux or macOS Laptop / Server (One Command)

```bash
git clone https://github.com/SidlearnsGit/OpsNexus
cd OpsNexus

# Auto-detect Docker or fall back to local Python + Node
./scripts/start-local.sh

# Explicit modes
./scripts/start-local.sh local        # No Docker required
./scripts/start-local.sh docker       # Docker Compose core app
./scripts/start-local.sh monitoring   # Docker Compose + Prometheus (:9090) + Grafana (:3000)

# Stop everything cleanly (keeps your saved data)
./scripts/start-local.sh stop
```

### Option 3: Docker Compose Directly (Using Pre-Built Docker Hub Images)

No compiler, Python, or Node required — just Docker:

```bash
cp .env.example .env
docker compose pull
docker compose up -d --wait                    # Core app only (low RAM)
docker compose --profile monitoring up -d      # With Prometheus + Grafana
```

### Option 4: Full K3s + Helm + Argo CD + Monitoring (Linux VM)

See [docs/deployment-and-rollback.md](deployment-and-rollback.md), [argocd/README.md](../argocd/README.md), and the unified CLI:

```bash
./scripts/opsnexus.sh status          # Unified status across Compose, K3s, Argo CD & endpoints
./scripts/opsnexus.sh deploy-k8s      # Phase 4: K3s + Helm + read-only RBAC verification
./scripts/opsnexus.sh deploy-gitops   # Phase 5: Argo CD GitOps + drift self-heal
./scripts/opsnexus.sh up-monitoring   # Phase 6: Compose + Prometheus + Grafana
./scripts/opsnexus.sh verify-all      # Run every available local/manifest check
```

> **Rocky Linux 9 + K3s Note:** Allow K3s internal pod/service CIDRs in `firewalld` so `metrics-server` and Argo CD communicate properly:
> ```bash
> sudo firewall-cmd --permanent --zone=trusted --add-source=10.42.0.0/16
> sudo firewall-cmd --permanent --zone=trusted --add-source=10.43.0.0/16
> sudo firewall-cmd --reload
> ```

---

## 8. Stopping & Cleaning Up Safely

| Mode | Command | Data Preserved? |
|---|---|---|
| Windows launcher | `.\scripts\start-windows.ps1 -Stop` | Yes |
| Linux/macOS launcher | `./scripts/start-local.sh stop` | Yes |
| Docker Compose (keep data) | `docker compose --profile monitoring down` | Yes (named volumes kept) |
| Monitoring only (save RAM) | `docker compose stop prometheus grafana` | Yes |
| Compose full wipe (reset DB) | `docker compose --profile monitoring down -v` | **No** (deletes volumes) |
| K3s port-forward | `Ctrl+C` in the terminal running `port-forward` | Yes |
| Remove Argo CD app | `kubectl delete -f argocd/application.yaml` | Removes app resources |
| Stop K3s (keep state) | `sudo systemctl stop k3s` | Yes |

---

## 9. What You Can Learn from This Project

- **Full-Stack Engineering:** Clean REST API design, Pydantic v2 validation, SQLite WAL persistence, React Router v7, Context-based auth, custom glassmorphic CSS & 60fps HTML5 Canvas animation with reduced-motion accessibility.
- **Application Security:** Memory-hard `scrypt` hashing, opaque server-side sessions (`HttpOnly`, `SameSite=Lax`, SHA-256 DB storage), zero hardcoded passwords (first-run interactive setup), RBAC enforcement, DNS-1123 validation preventing path traversal, least-privilege CI tokens, non-root containers, read-only root filesystems, and `cap_drop: [ALL]`.
- **CI/CD & Supply Chain:** Scoped Buildx caching, `pip-audit`, `npm audit`, `trivy-action@v0.36.0` vulnerability gating, immutable `sha-*` image tagging, and secret masking.
- **Kubernetes & SRE:** Single-writer SQLite RWO PVC strategy (`maxSurge: 0, maxUnavailable: 1`), `checksum/config` rolling restarts, liveness vs. readiness probes, namespace-scoped read-only `Role`, Helm templating, Argo CD drift self-healing, Prometheus metric cardinality control, alert rules, and real incident troubleshooting (including K3s `DiskPressure` and Rocky Linux `firewalld`).

---

## 10. Real Issues Solved During Build

All 20 real issues hit and resolved across Phases 1–6 are documented in [docs/issues-and-resolutions.md](issues-and-resolutions.md), including:
- Read-only rootfs Nginx `envsubst` crash (`tmpfs` fix on `/etc/nginx/conf.d`)
- `react-router` high-severity `npm audit` findings (upgraded to `^7.18.8`)
- `aquasecurity/trivy-action` un-prefixed tag removal (`v0.36.0`)
- Archived `nginxinc/nginx-unprivileged` base image CVEs (`nginx/nginx-unprivileged:alpine` + `apk upgrade`)
- Docker Hub PAT scope (`401 insufficient scopes`)
- K3s `DiskPressure` taint at 93% `/` disk usage
- Rocky Linux 9 `firewalld` blocking `metrics-server` port `10250`
- Prometheus first-scrape race condition in automated verification

---

## 11. Expected Interview Questions & Model Answers

### Architecture & Design
1. **Why did you choose SQLite instead of PostgreSQL?**  
   To satisfy the zero-paid-hosting, single-VM, portable-anywhere goal without running an extra database service. We enabled `WAL` mode, foreign keys, `busy_timeout = 5000`, and parameterized queries. For multi-node HA production scale, switching the DB layer to PostgreSQL would be the natural next step.
2. **Why `replicas: 1` with `RollingUpdate (maxSurge: 0, maxUnavailable: 1)` for the backend?**  
   SQLite uses a single-writer file on a `ReadWriteOnce` PVC. If two pods mounted it simultaneously during a surge rollout, they would hit lock contention or attach errors. `maxSurge: 0, maxUnavailable: 1` terminates the old pod before launching the new one.
3. **Why did you avoid mock data for the Kubernetes integration?**  
   When no cluster credentials are present, the API honestly returns `connected: false` (and `503` on resource queries) instead of fabricating pods. That ensures operators and SREs never mistake synthetic data for real cluster state.

### Backend & Security
4. **How do you store passwords and manage sessions?**  
   Passwords use Python stdlib `hashlib.scrypt` (memory-hard, random 16-byte salt, constant-time `hmac.compare_digest` verification). Sessions use opaque `secrets.token_urlsafe(32)` tokens stored only as SHA-256 digests in SQLite and sent via `HttpOnly; SameSite=Lax` cookies — enabling real server-side revocation on logout and zero JWT signing-key leakage risk.
5. **How do you avoid hardcoded default admin passwords?**  
   Either bootstrap from runtime env vars (`OPSNEXUS_ADMIN_EMAIL` / `OPSNEXUS_ADMIN_PASSWORD`) when the `users` table is empty, or use the one-time `/api/v1/auth/setup` endpoint, which locks itself out with `409 Conflict` as soon as a user exists.
6. **How is the Kubernetes integration secured against abuse?**  
   It performs HTTP `GET` requests only (zero `subprocess`/shell calls), validates every namespace/pod/container name against a strict DNS-1123 regex to prevent path traversal, caps `tailLines`, and runs under a namespace-scoped read-only `Role` (`get`, `list`, `watch` on pods/services/deployments/metrics and `get` on `pods/log`).
7. **How does Release Management enforce human-in-the-loop safety?**  
   Production release transitions and all rollback decisions require an `operator`/`admin` role, a non-empty audit note, and an explicit `confirmed: true` flag. Viewers receive `403 Forbidden`.

### Containers & CI/CD
8. **What security hardening did you apply to the Docker images?**  
   Multi-stage builds (minimal runtime layers), non-root users (`10001` backend, `101` unprivileged Nginx), `read_only: true` root filesystems with minimal `uid`/`gid`-scoped `tmpfs` mounts, `cap_drop: [ALL]`, `no-new-privileges:true`, `apk upgrade --no-cache`, and `.dockerignore` excluding secrets/tests/venvs.
9. **What broke with `read_only: true` on the frontend container, and how did you fix it?**  
   `nginx/nginx-unprivileged` runs `envsubst` on startup to write `/etc/nginx/conf.d/default.conf`, which failed on a read-only rootfs. Mounting a writable `tmpfs` at `/etc/nginx/conf.d:uid=101,gid=101,mode=0755` solved it cleanly without relaxing `read_only: true`.
10. **How did you fix the Trivy and `npm audit` CI failures?**  
    Upgraded `react-router-dom` from `^6.28.0` to `^7.18.8` (eliminated high-severity advisories, `0` runtime vulnerabilities), moved `aquasecurity/trivy-action` from removed `@0.28.0` to `@v0.36.0`, and switched from archived `nginxinc/nginx-unprivileged:1.27-alpine` to maintained `nginx/nginx-unprivileged:alpine` with `apk upgrade --no-cache`.
11. **Why did you scope Buildx GitHub Actions caches by component?**  
    Matrix jobs for `backend` and `frontend` share the default cache scope unless `scope=${{ matrix.component }}` is set, causing cache overwrites. Scoping isolates layer caches and speeds up CI.

### Kubernetes, Helm & Argo CD
12. **How do ConfigMap updates trigger a backend restart in Helm?**  
    By adding `checksum/config: {{ include (print $.Template.BasePath "/configmap.yaml") . | sha256sum }}` to the Pod template annotations in `helm/opsnexus/templates/backend.yaml`, forcing Kubernetes to roll the Deployment whenever ConfigMap values change.
13. **How do you test that RBAC really is read-only?**  
    Using `kubectl auth can-i`: verifying `get pods` / `get deployments` return `yes` while `delete pods` / `create secrets` return `no` (handling exit code `1` with `|| true` in bash scripts).
14. **How does Argo CD enforce least privilege and handle drift?**  
    The `Application` uses a custom `AppProject` (`opsnexus`) restricted solely to namespace `opsnexus` and whitelisted resource kinds (no cluster-scoped resources or `Secret`s in Git). `selfHeal: true` detects manual drift (like `kubectl scale --replicas=3`) and reverts back to Git state automatically.
15. **How do you roll back an Argo CD-managed release?**  
    Prefer `git revert <bad-commit-sha>` and push to `master` so Git stays the source of truth and Argo CD reconciles automatically. For emergency manual rollback, temporarily pause `automated` sync, run `argocd app rollback`, and then fix Git.

### Monitoring, SRE & Troubleshooting
16. **How do you prevent high-cardinality Prometheus labels?**  
    The HTTP middleware labels requests with the FastAPI **route template** (`request.scope["route"].path`, e.g., `/api/v1/applications/{application_id}`) rather than raw URLs with IDs or query strings.
17. **What is the difference between `/health/live` and `/health/ready`?**  
    `/health/live` checks whether the process is responsive (restarts hung pods if failing). `/health/ready` executes `SELECT 1` against SQLite and returns `503` if the database is unreachable (removes the pod from Service traffic without needlessly restarting it).
18. **How did you resolve the K3s `DiskPressure` eviction in your Linux VM?**  
    `/` reached 93% (3.2GB free), triggering `node.kubernetes.io/disk-pressure:NoSchedule`. Pruning unused Docker build cache/images and trimming journal logs dropped usage to 53% (21GB free); restarting `k3s` cleared kubelet's 5-minute transition timer so Argo CD pods scheduled immediately.
19. **Why did the Kubernetes Metrics tab return `503` on Rocky Linux 9 K3s, and how did you fix it?**  
    `metrics-server` logged `dial tcp <node-ip>:10250: connect: no route to host` because Rocky Linux 9's `firewalld` blocked pod-to-kubelet traffic. Adding K3s internal CIDRs (`10.42.0.0/16` and `10.43.0.0/16`) to the `trusted` zone fixed both `metrics-server` and internal Argo CD Redis connectivity without opening public ports.
20. **How would you debug `CrashLoopBackOff` vs. `ImagePullBackOff`?**  
    For `CrashLoopBackOff`, inspect `kubectl logs <pod> --previous` and `describe pod` (exit code, env/DB path, OOMKilled). For `ImagePullBackOff`, check `describe pod` Events for image name/tag typos, registry auth (`imagePullSecrets`), or VM network/TLS issues.

### Frontend
21. **How did you build the animated login background with zero extra packages and good accessibility?**  
    Layered the generated cosmic aurora image (50s CSS drift) with two undulating `mix-blend-mode: screen` wave overlays, a lightweight HTML5 `<canvas>` rendering twinkling haloed stars and diagonal comets every 2–3s, dual decoupled backlit halos behind the card, a circular icon-only Pause/Play toggle, and automatic disabling under `prefers-reduced-motion: reduce`.
22. **Why did you use an SVG logo component with `useId()` instead of a PNG?**  
    Inline SVGs stay infinitely crisp at every DPI (login card, sidebar, favicon) with minimal size and zero extra network requests; React's `useId()` guarantees unique `<linearGradient>` IDs when multiple logos render on the same page.

---

## 12. Related Documents

- [README.md](../README.md) — Quick-start overview & service ports
- [docs/deployment-and-rollback.md](deployment-and-rollback.md) — Detailed Compose, K3s, Helm & rollback instructions
- [docs/troubleshooting-runbook.md](troubleshooting-runbook.md) — 7 repeatable K3s failure drills
- [docs/issues-and-resolutions.md](issues-and-resolutions.md) — Complete log of all 20 real issues & fixes
- [docs/interview-demo-scenarios.md](interview-demo-scenarios.md) — 2–3 minute live interview walkthrough scripts
- [argocd/README.md](../argocd/README.md) — Private Argo CD setup & GitOps rollback steps
