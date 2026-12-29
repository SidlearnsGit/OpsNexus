# OpsNexus Security Guide

## Status Labels
- **IMPLEMENTED & TESTED LOCALLY**: Verified via automated pytest/Vitest/lint suites in this workspace.
- **NOT VERIFIED**: Requires live cluster, external TLS CA, or GitHub credentials.

## Controls Implemented

| Control | Implementation | Status |
|---|---|---|
| Password Hashing | Scrypt/PBKDF2 via `backend/app/security.py` (unchanged) | IMPLEMENTED & TESTED LOCALLY |
| Session Security | HttpOnly SameSite cookies, hashed tokens in SQLite, startup purge (`purge_expired_sessions`) | IMPLEMENTED & TESTED LOCALLY |
| CSRF Protection | Double-submit `opsnexus_csrf` cookie + `X-CSRF-Token` header + `Origin` validation for cookie-authenticated mutations (`backend/app/deps.py`) | IMPLEMENTED & TESTED LOCALLY |
| Rate Limiting | Thread-safe sliding-window limiter on `/api/v1/auth/login` and `/api/v1/auth/setup` (`backend/app/rate_limit.py`) | IMPLEMENTED & TESTED LOCALLY |
| Atomic Initial Setup | SQLite `BEGIN IMMEDIATE` transaction prevents concurrent setup race (`backend/app/routers/auth.py`) | IMPLEMENTED & TESTED LOCALLY (6-thread regression test) |
| Trusted Proxies | `X-Forwarded-For` honored only when direct peer IP matches `OPSNEXUS_TRUSTED_PROXIES` | IMPLEMENTED & TESTED LOCALLY |
| Production Policy Guards | Centralized `backend/app/services/policy.py` enforces `confirmed=true` on both `POST /releases` and `PATCH /releases/{id}/status`, plus direct prod `PATCH /applications/{id}` version/image changes | IMPLEMENTED & TESTED LOCALLY |
| Separation of Duties | Requester cannot approve their own rollback request when `OPSNEXUS_REQUIRE_SEPARATE_ROLLBACK_APPROVER=true` | IMPLEMENTED & TESTED LOCALLY |
| Audit Logging | Persistent `audit_logs` table + redacted JSON logs (`actor`, `action`, `resource`, `result`, `request_id`, `ip_address`) | IMPLEMENTED & TESTED LOCALLY |
| Protected `/metrics` | Requires `OPSNEXUS_METRICS_TOKEN` Bearer header or admin/operator session (`frontend/nginx.conf` returns `403` publicly) | IMPLEMENTED & TESTED LOCALLY |
| Security Headers | `Content-Security-Policy`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, optional `Strict-Transport-Security` (HSTS) | IMPLEMENTED & TESTED LOCALLY |
| Container Hardening | Non-root users (`10001`/`101`), `read_only: true`, `cap_drop: [ALL]`, `no-new-privileges:true`, deterministic `npm ci` | IMPLEMENTED (Docker runtime rebuild NOT VERIFIED locally) |
| Kubernetes Hardening | Read-only namespaced RBAC, `seccompProfile: RuntimeDefault`, `readOnlyRootFilesystem: true`, `NetworkPolicy`, `startupProbe`, TLS-enabled `values-prod.yaml` | IMPLEMENTED (K3s apply NOT VERIFIED after v2 edits) |

## Secrets Management
- Never commit `.env`, kubeconfigs, TLS private keys, or API tokens.
- Reference `.env.example` and `k8s/secret.example.yaml`.
- Optional secrets injected at runtime via environment variables or Kubernetes `Secret` (`opsnexus-secrets`):
  - `OPSNEXUS_ADMIN_EMAIL`, `OPSNEXUS_ADMIN_PASSWORD`
  - `OPSNEXUS_METRICS_TOKEN`
  - `OPSNEXUS_GITHUB_TOKEN` (read-only `actions:read`)
  - `OPSNEXUS_GITHUB_DISPATCH_TOKEN` (narrowly scoped `actions:write` for `rollback.yml` only)

## Remaining Security Hardening Notes
- Pin GitHub Actions `uses:` references to 40-char commit SHAs before production use.
- Pin Docker base image digests (`@sha256:...`) when online via `docker buildx imagetools inspect`.
- In-memory rate limiter resets on backend restart and assumes a single SQLite writer replica.
