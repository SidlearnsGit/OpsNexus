# CI/CD Pipeline Guide

Workflows live in `.github/workflows/ci.yml` and `.github/workflows/rollback.yml`.

## Pipeline Flow (`ci.yml`)
1. **backend-ci**: `ruff check .`, `pytest tests --cov=app --cov-fail-under=75`, `bandit -r app -ll -q`, `pip-audit -r requirements.txt`.
2. **frontend-ci**: `npm ci`, `npm run lint`, `npm test`, `npm run build`, `npm audit --omit=dev --audit-level=high`.
3. **validate-manifests**: Hadolint on both Dockerfiles, ShellCheck on `scripts/*.sh`, `helm lint helm/opsnexus` (with `values.schema.json`), PyYAML/JSON checks, `helm template` for dev & prod.
4. **build-scan-publish**: **Single build** tagged with immutable `sha-<7>` -> Trivy scan (`CRITICAL,HIGH`, `ignore-unfixed: true`) -> CycloneDX SBOM via Syft (uploaded as artifact) -> `docker push` of the **exact scanned image** (no rebuild between scan & push!).
5. **promote-gitops-dev** (push to `master`/`main` only): Updates `helm/opsnexus/values-dev.yaml` to `sha-<7>` and commits with `[skip ci]` to prevent infinite loops.

## Required GitHub Repository Secrets
| Secret | Purpose | Scope |
|---|---|---|
| `DOCKERHUB_USERNAME` | Docker Hub registry login | Repository secret |
| `DOCKERHUB_TOKEN` | Docker Hub PAT (Read/Write) | Repository secret |
| `GITHUB_TOKEN` (built-in) | `promote-gitops-dev` commit with `permissions: contents: write` | Built-in |

## Controlled Rollback Workflow (`rollback.yml`)
Triggered via `workflow_dispatch` (manually or via OpsNexus backend when `OPSNEXUS_GITHUB_DISPATCH_TOKEN` is configured):
- Strictly validates `target_image_ref`, `target_digest`, `rollback_id`, and refuses mutable `:latest` tags.
- No shell `eval` or string-interpolated scripts; inputs are passed via environment variables.
- Runs `helm lint` and `helm template` before committing `[skip ci]` tag revert to `values-dev.yaml` or `values-prod.yaml`.
- Uses GitHub Environments (`development` / `production`) so production rollbacks can require manual reviewer approval.

## Verification Status
- Local checks (`ruff`, `pytest`, `eslint`, `vitest`, `vite build`, PyYAML/JSON validation): **TESTED LOCALLY**.
- v1 CI pipeline (build, Trivy scan, Docker Hub push): **TESTED IN CI** (on `master` commit `996be69`).
- v2 CI workflow updates (Hadolint, ShellCheck, Bandit, `pytest-cov`, Syft SBOM, `promote-gitops-dev`, `rollback.yml`): **NOT VERIFIED IN CI** (not yet pushed to GitHub).
- Full 40-char SHA pinning of GitHub Actions: **NOT VERIFIED** (requires online SHA lookup; documented in `ci.yml` and `KNOWN_LIMITATIONS.md`).
