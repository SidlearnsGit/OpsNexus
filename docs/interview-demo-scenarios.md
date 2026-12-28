# Interview Demo Scenarios

Use these concise 2–3 minute walkthroughs to showcase **OpsNexus** during DevOps / SRE interviews.

## Scenario 1: Full Lifecycle in One Platform
1. Start OpsNexus (`docker compose --profile monitoring up -d`).
2. Complete **Initial Admin Setup** (explain: zero hardcoded secrets; scrypt hashing + opaque SHA-256 server-side sessions in HttpOnly cookies).
3. Register a service (`payments-api`) with environment, K8s namespace, image tag, and health endpoint.
4. Record release `1.0.0`, then `1.1.0`, and walk through a **human-approved rollback** request showing the audit trail and explicit confirmation gate.

## Scenario 2: Security & Least-Privilege Design
1. Create a `viewer` user (admin-only API) and show `403 Forbidden` on write endpoints.
2. Show `backend/app/services/k8s.py`: HTTP `GET` only, zero `subprocess`/shell calls, DNS-1123 validation preventing path traversal, capped log `tailLines`.
3. Show `helm/opsnexus/templates/rbac.yaml`: namespace-scoped `Role` (no `ClusterAdmin`), non-root containers (`UID 10001` backend, `UID 101` Nginx), `cap_drop: [ALL]`.

## Scenario 3: CI/CD Supply-Chain Hygiene
1. Walk through `.github/workflows/ci.yml`:
   - Least-privilege `GITHUB_TOKEN` (`contents: read` default) and Docker Hub credentials stored strictly in GitHub Secrets (`DOCKERHUB_USERNAME`, `DOCKERHUB_TOKEN`).
   - `ruff`, `pytest`, `pip-audit`, `eslint`, `vitest`, `tsc`, `npm audit`, `helm lint`, and `trivy` HIGH/CRITICAL container scanning.
   - Versioned `sha-*` tags published to Docker Hub (`vensid007/opsnexus-*`) only after passing all gates.

## Scenario 4: GitOps Drift & Incident Recovery
1. Open Argo CD privately via `kubectl port-forward`.
2. Scale a deployment manually with `kubectl scale` and show Argo CD detecting drift and self-healing back to Git.
3. Intentionally deploy a bad image tag (`ImagePullBackOff`), capture diagnosis commands from `docs/troubleshooting-runbook.md`, log the incident and investigation notes in OpsNexus, roll back via `git revert` / `helm rollback`, and confirm recovery on Grafana + `/health/ready`.
