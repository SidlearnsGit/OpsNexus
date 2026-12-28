# OpsNexus — Issues Encountered & Worked Resolutions

A factual log of real issues hit while building, containerizing, running CI/CD, and deploying **OpsNexus** across Phases 1–6 (Windows dev machine, GitHub Actions, Docker Hub, and Rocky Linux VM `dockerVM`), along with the exact resolutions applied.

---

## Phase 1 — Application, Tooling & Local UI

### 1. Backend Ruff `E501` line-length violations
- **Issue:** `ruff check backend` reported 4 lines exceeding 100 characters (`config.py`, `main.py`, `routers/applications.py`, `routers/dashboard.py`).
- **Resolution:** Wrapped those 4 lines to stay within 100 characters. Re-running `ruff check backend` passed with zero issues.

### 2. Frontend ESLint 9 CLI flag incompatibility
- **Issue:** `eslint . --ext ts,tsx` is unsupported in ESLint 9 flat config.
- **Resolution:** Updated `frontend/package.json` `"lint"` script to `"eslint ."`.

### 3. npm 12 `--` argument forwarding & sandboxed dev server reachability
- **Issue:** `npm --prefix frontend run dev -- --host 127.0.0.1 --port 5173` failed with `EUNKNOWNCONFIG`. On Windows, servers started inside the sandbox also cannot be reached by the host browser.
- **Resolution:** Launched Vite directly via `frontend\node_modules\.bin\vite.cmd frontend --host 127.0.0.1 --port 5173` and ran both backend (`:8000`) and frontend (`:5173`) outside the sandbox when previewing in the browser.

---

## Phase 2 — Docker & Docker Compose

### 4. Read-only root filesystem startup failure on Nginx template rendering
- **Issue:** `nginx/nginx-unprivileged` renders `/etc/nginx/templates/default.conf.template` into `/etc/nginx/conf.d/default.conf` on startup. Under `read_only: true` in `docker-compose.yml` without a writable mount on `/etc/nginx/conf.d`, startup fails.
- **Resolution:** Updated `docker-compose.yml` to add explicit non-root `tmpfs` mounts:
  - Backend (UID `10001`): `/tmp:uid=10001,gid=10001,mode=0755`
  - Frontend (UID `101`): `/tmp`, `/var/cache/nginx`, `/var/run`, and `/etc/nginx/conf.d` (all `uid=101,gid=101,mode=0755`).

### 5. Intermittent TLS resets on VMware Linux VM (`dockerVM`)
- **Issue:** Occasional `read: connection reset by peer` against `registry-1.docker.io` / `production.cloudfront.docker.com`, and `TLS: unspecified error` during `apk upgrade --no-cache` inside Docker build.
- **Resolution:**
  - Retried image pulls sequentially (`docker pull ...`) or pulled CI-built images directly (`docker compose pull && docker compose up -d --wait`) instead of rebuilding locally.
  - Checked VM clock (`date -u`) and documented lowering VMware NAT MTU (`sudo ip link set dev <iface> mtu 1400`) when resets recur.

---

## Phase 3 — GitHub Actions CI, Security Scanning & Docker Hub

### 6. High-severity `react-router` vulnerabilities in `npm audit`
- **Issue:** CI step `npm audit --omit=dev --audit-level=high` failed on `react-router` `6.0.0 - 7.18.2`.
- **Resolution:** Upgraded `react-router-dom` from `^6.28.0` to `^7.18.8` (commit `076cc22`). Result: `found 0 vulnerabilities`, all 3 Vitest files (4 tests) and `vite build` passed, and React Router v6 future-flag warnings were eliminated.

### 7. Removed un-prefixed `aquasecurity/trivy-action@0.28.0` tag
- **Issue:** GitHub Actions failed with `Unable to resolve action 'aquasecurity/trivy-action@0.28.0', unable to find version '0.28.0'` (following Aqua Security's March 2026 migration to `v`-prefixed tags).
- **Resolution:** Updated `.github/workflows/ci.yml` to `aquasecurity/trivy-action@v0.36.0` (commit `223d079`).

### 8. Docker Hub push `401 Unauthorized: access token has insufficient scopes`
- **Issue:** Backend image passed build and Trivy scan but failed to push to Docker Hub because the PAT lacked Write permission (or repo auto-creation failed on the free plan). Re-running initially also caused confusion when viewing the *previous* failed attempt instead of clicking **View latest attempt**.
- **Resolution:** Created public repositories `vensid007/opsnexus-backend` and `vensid007/opsnexus-frontend`, generated a Docker Hub PAT with **Read & Write** scope, updated `DOCKERHUB_TOKEN` in GitHub Actions secrets, and checked the latest attempt in Actions.

### 9. Trivy scan failure on archived `nginxinc/nginx-unprivileged:1.27-alpine`
- **Issue:** The frontend container image failed Trivy HIGH/CRITICAL scanning due to unpatched OS CVEs in the archived `nginxinc/nginx-unprivileged` repository.
- **Resolution:** Switched `frontend/Dockerfile` to maintained `nginx/nginx-unprivileged:alpine` and ran `apk upgrade --no-cache` as `USER 0` before dropping back to non-root `USER 101` (commit `839dfb4`).

### 10. CI workflow hardening & cache isolation
- **Issue:** Both `backend` and `frontend` matrix jobs shared the default Buildx GHA cache scope; no manual trigger (`workflow_dispatch`); `github.sha` was interpolated directly in `run:`; pure YAML/Grafana JSON files weren't validated in CI.
- **Resolution:** Updated `.github/workflows/ci.yml` (commit `a289c79`) to add `workflow_dispatch`, scoped caches (`scope=${{ matrix.component }}`), `env:`-bound variables, and a PyYAML/JSON manifest validation step.

### 11. Registry & GitHub URL consistency
- **Issue:** Early drafts mixed GHCR and Docker Hub references and placeholder usernames/`OpsNexus.git` URLs.
- **Resolution:** Replaced every `GHCR` reference (including `project requirements.txt`) with Docker Hub (`docker.io/vensid007/opsnexus-*`), and normalized repo links to `https://github.com/SidlearnsGit/OpsNexus`.

---

## Git & Repository Sync

### 12. `non-fast-forward` push rejection on `master`
- **Issue:** `git push` was rejected because `origin/master` contained an unrelated GitHub `Initial commit` (`1358caa`) with `LICENSE` and a 1-line `README.md`.
- **Resolution:** Merged `origin/master` with `--allow-unrelated-histories`, kept the full project `README.md`, preserved GitHub's `LICENSE`, committed merge `1e3822d`, and pushed cleanly with no force-push.

### 13. Transient `Recv failure: Connection was reset` on `git push`
- **Issue:** Pushing commit `a2f3349` initially failed twice with a TCP connection reset to GitHub.
- **Resolution:** Retried `git push origin master` once connectivity stabilized; push succeeded (`d87ff9b..a2f3349`).

---

## Phase 4 — K3s & Helm

### 14. ConfigMap changes did not trigger backend pod restart & missing prod frontend tag
- **Issue:** Updating `backend.config.*` values updated the ConfigMap without restarting the backend pod; `helm/opsnexus/values-prod.yaml` set `backend.image.tag: "0.1.0"` but omitted `frontend.image.tag`.
- **Resolution:** Added `checksum/config` pod template annotation to `helm/opsnexus/templates/backend.yaml` and set `frontend.image.tag: "0.1.0"` + `pullPolicy: Always` in `helm/opsnexus/values-prod.yaml` (commit `e8eeac3`).

### 15. Silent Step 1 exit in `scripts/verify-phase4.sh` & `kubectl auth can-i` exit code
- **Issue:** `command -v kubectl` / `helm` / `kubectl cluster-info` exited silently under `set -euo pipefail` when K3s/Helm were not yet installed. Additionally, `kubectl auth can-i` returns exit code `1` when answering `no`, which would abort negative RBAC assertions.
- **Resolution:** Added explicit error messages with install instructions for K3s/Helm/kubeconfig and appended `|| true` on negative `kubectl auth can-i` checks (commits `e8eeac3`, `d87ff9b`).

---

## Phase 5 — Argo CD GitOps

### 16. Least-privilege `AppProject` mismatch & branch name in docs
- **Issue:** `argocd/application.yaml` referenced `project: default` instead of the custom least-privilege `AppProject` (`opsnexus`), and `argocd/README.md` rollback docs referenced `origin main` instead of `origin master`.
- **Resolution:** Switched `argocd/application.yaml` to `project: opsnexus`, set explicit `helm.releaseName: opsnexus-demo`, updated `argocd/README.md` to `origin master`, and documented uninstalling manual Phase 4 Helm releases before Argo CD sync (commit `a2f3349`).

### 17. K3s `DiskPressure` taint evicted Argo CD pods (`Pending`, empty `sync=`/`health=`)
- **Issue:** Root filesystem `/` on `dockerVM` hit **93% used (3.2G free)**, triggering `node.kubernetes.io/disk-pressure:NoSchedule`. Old Argo CD pods were evicted, new ones stayed `Pending`, and `verify-phase5.sh` printed empty `sync= health=`.
- **Resolution:**
  - Pruned unused Docker build cache/images (`docker builder prune -af`, `docker image prune -af`) and trimmed journals (`sudo journalctl --vacuum-size=200M`), reducing `/` to **53% used (21GB free)**.
  - Restarted K3s (`sudo systemctl restart k3s`) to clear kubelet's 5-minute transition timer immediately.
  - Deleted terminated pods and waited for `argocd-application-controller-0` and `argocd-redis` (which briefly timed out during startup) to become ready. Phase 5 then passed.

### 18. `portforward.go` `connection reset by peer` warnings for Argo CD UI
- **Issue:** `kubectl -n argocd port-forward svc/argocd-server 8443:443` logged `read: connection reset by peer`.
- **Resolution:** Confirmed harmless (idle browser keep-alive / self-signed TLS rejection). Accessing **`https://127.0.0.1:8443`** (not `http://`) and accepting the self-signed certificate resolves UI access.

---

## Phase 6 — Monitoring & Integration

### 19. Prometheus first-scrape race condition in `scripts/verify-phase6.sh`
- **Issue:** `docker compose --profile monitoring up -d --wait` completed in `9.6s`, before Prometheus's `15s` first scrape of `backend:8000`, so the immediate `"health":"up"` check exited early even though all 4 containers were healthy.
- **Resolution:** Added a retry loop (up to 45s) waiting for `opsnexus-backend` target health `"up"` in `scripts/verify-phase6.sh`, and integrated all 6 phases under `scripts/opsnexus.sh`.

### 20. Rocky Linux 9 `firewalld` blocking K3s `metrics-server` (`no route to host`)
- **Issue:** OpsNexus UI **Kubernetes → Metrics** tab returned `503 Service Unavailable` for `apis/metrics.k8s.io/v1beta1`. In `kube-system`, `metrics-server` stayed `0/1 Running` with `dial tcp <node-ip>:10250: connect: no route to host` because Rocky Linux 9's `firewalld` blocked K3s pod traffic (`10.42.0.0/16`, `10.43.0.0/16`) from reaching kubelet port `10250` (and caused intermittent internal `10.43.x.x:6379` Redis timeouts for Argo CD).
- **Resolution:** Added official K3s internal CIDR rules to `firewalld`'s `trusted` zone (no public exposure):
  ```bash
  sudo firewall-cmd --permanent --zone=trusted --add-source=10.42.0.0/16
  sudo firewall-cmd --permanent --zone=trusted --add-source=10.43.0.0/16
  sudo firewall-cmd --reload
  kubectl -n kube-system rollout status deploy/metrics-server --timeout=90s
  kubectl top pods -n opsnexus
  ```
  `metrics-server` became `1/1 Ready`, and live pod CPU/memory appeared in **OpsNexus → Kubernetes → Metrics**.
