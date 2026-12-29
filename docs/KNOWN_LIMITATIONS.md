# Known Limitations & Honest Blockers

1. **Single-node SQLite**: OpsNexus must run with **1 backend replica**. Horizontal write scaling requires migrating to PostgreSQL (intentionally avoided here to stay minimal and zero-cost).
2. **In-memory rate limiter**: `backend/app/rate_limit.py` resets on container restart and does not share counters across multiple replicas.
3. **Offline local verification gaps**: The local Windows workspace has Python (`.venv`) and Node/npm, but does **not** have `docker`, `helm`, `kubectl`, `shellcheck`, `hadolint`, `syft`, `trivy`, or `pytest-cov` installed. Those checks are configured in `.github/workflows/ci.yml` and marked `NOT VERIFIED` locally.
4. **GitHub Action SHA pinning**: `.github/workflows/ci.yml` and `rollback.yml` currently reference major/minor tags (`@v4`, `@v3.1.0`, `@v0.36.0`) because offline editing cannot verify upstream 40-char commit SHAs. Pin SHAs online via Dependabot or `pin-github-action`.
5. **Docker base image digests**: Dockerfiles document how to pin `@sha256:...` digests via `docker buildx imagetools inspect`, not fabricated offline.
6. **Live GitOps rollback dispatch**: Requires `OPSNEXUS_GITHUB_DISPATCH_TOKEN` configured at runtime and pushing `enhancement/opsnexus-v2` to GitHub. Until then, approvals remain honestly in `approved` / `unconfigured` state with manual `git revert` fallback.
7. **Live K3s v2 deployment & alerts**: `NetworkPolicy`, `PDB`, `ServiceMonitor`, `readOnlyRootFilesystem`, TLS `values-prod.yaml`, Alertmanager webhook, and `kube-prometheus-stack` values are YAML-validated locally and ready for K3s testing once pushed/applied.
8. **No Playwright browser E2E suite yet**: Frontend uses Vitest + React Testing Library (7 files, 10 tests); Playwright E2E is deferred.
9. **Backend test coverage % not measured locally**: `pytest-cov` is configured in CI (`--cov-fail-under=75`) but not installed in the offline `.venv`.
10. **Log aggregation (Loki/Alloy)**: Optional future addition if VM RAM budget permits; structured JSON stdout logs are already implemented.
