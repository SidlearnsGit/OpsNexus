# OpsNexus v2 — Upgrade Baseline

**Branch:** `enhancement/opsnexus-v2`  
**Base Commit:** `996be69` (`Add Sridhar Nadhannagaru copyright and authorship metadata across project`)  
**Date:** 2026-12-29  
**Reference Audit:** `C:\Users\NASRIDHA\OPSNEXUS_AUDIT.md` (overall baseline score: **6.8 / 10**)

## Baseline Git State
- Current branch: `enhancement/opsnexus-v2` (branched from `996be69`; `master` untouched).
- Working tree: clean (0 uncommitted changes).

## Baseline Test & Build Results (Executed Locally on Windows)
- `backend\.venv\Scripts\ruff.exe check backend` → `All checks passed!`
- `backend\.venv\Scripts\pytest.exe backend/tests` → `8 passed, 1 warning` (`StarletteDeprecationWarning` on `httpx` / `httpx2`, `3.62s`)
- `npm --prefix frontend run lint` → exited `0`
- `npm --prefix frontend test` → `3 test files passed (4 tests)`, `7.59s`
- `npm --prefix frontend run build` → clean build (`index-DU9-tsh3.css` 14.95 kB, `index-D7SgdFhx.js` 233.57 kB)

## Local Tool Availability (Environment-Dependent Tests)
| Tool | Status | Impact |
|---|---|---|
| Python 3.14.3 (`.venv`) | Available | Backend lint, tests, migrations, backup/restore tests runnable locally |
| Node.js v26 / npm 12 | Available | Frontend lint, Vitest, Vite build runnable locally |
| `docker` / `docker compose` | MISSING | Live container builds & Compose smoke tests must run in CI / VM |
| `helm` | MISSING | `helm lint` / `helm template` must run in CI / VM |
| `kubectl` | MISSING | Live K3s / Argo CD / `kube-prometheus-stack` verification must run on VM |
| `shellcheck`, `hadolint`, `syft`, `trivy` | MISSING | Executed via GitHub Actions workflow |

## Baseline Verified Architecture & Limitations
- **Implemented & real:** Auth (`scrypt` + SHA-256 opaque DB sessions), CRUD for applications/releases/incidents/notes, read-only Kubernetes HTTP API client (`in_cluster` or `kubeconfig`), Prometheus metrics endpoint, Dockerfiles, Compose, GitHub Actions CI, K3s manifests, Helm chart, Argo CD `AppProject`/`Application`, Compose monitoring stack.
- **Metadata-only / missing live wiring:**
  - Rollback approval updates SQLite only (does not trigger GitOps/Argo CD).
  - No GitHub Actions workflow-run visibility inside the UI.
  - Monitoring is Docker Compose-only (no K3s `kube-prometheus-stack` or Alertmanager webhook receiver).
- **Verified baseline vulnerabilities (confirmed directly in source):**
  1. `backend/app/routers/releases.py:104-150`: `POST /api/v1/releases` bypasses `confirmed=true` requirement when `environment="production"` and `status="deployed"`.
  2. `frontend/nginx.conf:29-33`: `/metrics` is proxied unauthenticated on port `8080`.
  3. `helm/opsnexus/values-prod.yaml`: `cookieSecure: "true"` combined with `tls: []` HTTP-only Traefik Ingress.
  4. `backend/app/routers/auth.py:98-117`: `SELECT COUNT(*)` + `INSERT` setup race under SQLite default `DEFERRED` transaction.
  5. `backend/app/routers/auth.py:124-147`: no login/setup rate limiting; no CSRF protection on cookie-authenticated mutations; no `Content-Security-Policy` or HSTS headers; no structured audit log.
  6. `backend/app/routers/releases.py:293-348`: no separation of duties (`requested_by == approved_by` permitted) and no validation against rolling back to `failed`/`pending` releases.
  7. `backend/app/routers/applications.py:111-159`: direct `PATCH` updates `current_version`/`image_ref` with no release/audit record.
  8. `backend/app/routers/dashboard.py:55` & `backend/app/main.py:106`: synchronous 5s K8s `/version` call blocks `/metrics` and dashboard requests.
  9. `frontend/src/pages/ReleasesPage.tsx:26`: shared `decisionNote` string state across all pending rollback cards.
  10. `backend/app/routers/incidents.py:73`: unvalidated `status_filter: str | None`.
  11. `frontend/Dockerfile:6`: `RUN npm ci || npm install` non-deterministic fallback.
  12. `.github/workflows/ci.yml`: mutable action tags, double image build (scan-then-rebuild TOCTOU), no automated GitOps image promotion.
  13. No DB schema migrations, no safe online SQLite backup/restore script, no `NetworkPolicy`/`seccompProfile`/`readOnlyRootFilesystem`/`startupProbe` in K8s/Helm, no `values.schema.json`.
  14. Test gaps: no connected-mode K8s tests, no `ReleasesPage`/`IncidentsPage`/`KubernetesPage`/user-management/pipeline UI tests, no coverage thresholds.

## Checkpoint / Resume Status
- **Completed:** Phase 0 (branch verified: `enhancement/opsnexus-v2`, base commit `996be69`, baseline lint/tests/build green, tool availability recorded, baseline vulnerabilities verified directly against source).
- **Next to resume:** **Phase 1 — Critical Security and Correctness Fixes** (`config.py`, `logging_utils.py`, `rate_limit.py`, `db.py` migrations + `BEGIN IMMEDIATE`, `services/audit.py`, `services/policy.py`, `routers/auth.py`, `routers/releases.py`, `routers/applications.py`, `frontend/nginx.conf`, `helm/opsnexus/values-prod.yaml`, `main.py`).
- **Pending phases:** Phases 1–15.

