# Known Limitations & Honest Blockers

1. **Single-node SQLite**: OpsNexus must run with **1 backend replica**. Horizontal write scaling requires migrating to PostgreSQL (intentionally avoided here to stay minimal and zero-cost).
2. **In-memory rate limiter**: `backend/app/rate_limit.py` resets on container restart and does not share counters across multiple replicas.
3. **Offline local verification gaps**: The local Windows workspace has Python (`.venv`) and Node/npm, but does **not** have `docker`, `helm`, `kubectl`, `shellcheck`, `hadolint`, `syft`, `trivy`, or `pytest-cov` installed. Prior v2 CI checks passed in GitHub Actions PR #1 (`3347185`); live Docker/K3s/Helm v3 checks remain pending on the Rocky Linux 9 VM.
4. **GitHub Action SHA pinning (RESOLVED in v3)**: All 10 actions across `.github/workflows/ci.yml` and `.github/workflows/rollback.yml` are now pinned to verified peeled 40-char commit SHAs resolved via `git ls-remote` (2026-12-30).
5. **Docker base image digests**: Dockerfiles document how to pin `@sha256:...` digests via `docker buildx imagetools inspect` (not yet pinned because `docker` is unavailable on this Windows host).
6. **Live GitOps rollback dispatch**: Requires `OPSNEXUS_GITHUB_DISPATCH_TOKEN` configured at runtime and live Argo CD reconciliation. Until then, approvals remain honestly in `approved` / `unconfigured` state with manual `git revert` fallback.
7. **Live K3s v3 deployment & alerts**: `NetworkPolicy`, `PDB`, `ServiceMonitor`, `backup-cronjob.yaml`, `readOnlyRootFilesystem`, TLS `values-prod.yaml`, Alertmanager webhook receiver, and `kube-prometheus-stack` values are ready; live execution via `scripts/verify-v3-vm.sh` is pending on the Rocky Linux 9 VM.
8. **No Playwright browser E2E suite yet**: Frontend uses Vitest + React Testing Library (7 files, 10 tests); Playwright E2E is deferred.
9. **Backend test coverage % not measured locally**: `pytest-cov` is configured in CI (`--cov-fail-under=75`) but not installed in the offline `.venv`.
10. **Log aggregation (Loki/Alloy)**: Optional future addition if VM RAM budget permits; structured JSON stdout logs are already implemented.
