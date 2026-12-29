# GitOps Workflow & Safe Rollback Architecture

## Core Principle
**OpsNexus never holds cluster-admin credentials.** Its Kubernetes ServiceAccount (`opsnexus-readonly`) is strictly read-only.

## Forward Promotion Flow
1. Developer pushes to `master`/`main`.
2. GitHub Actions tests, scans, generates SBOM, and pushes immutable `sha-<7>` image to Docker Hub.
3. `promote-gitops-dev` updates `helm/opsnexus/values-dev.yaml` with `[skip ci]`.
4. Argo CD (`argocd/application.yaml`) detects Git drift and syncs the `opsnexus` namespace automatically.
5. Production (`argocd/application-prod.yaml`) disables automated sync and disables pruning (`Prune=false`) — promotion occurs through a reviewed Git change and manual Argo CD sync.

## Safe Rollback Flow
1. **Operator** requests rollback to a prior `deployed` or `rolled_back` release (failed/pending and cross-environment targets are rejected).
2. **Independent approver** (different user from requester when `OPSNEXUS_REQUIRE_SEPARATE_ROLLBACK_APPROVER=true`) confirms and approves with a decision note.
3. Backend sets `status = 'approved'` — **it does NOT fake `executed` status or mutate `current_version` yet**.
4. If `OPSNEXUS_GITHUB_DISPATCH_TOKEN` is configured, backend dispatches `.github/workflows/rollback.yml` (`execution_status = 'dispatched'`). Otherwise it honestly sets `execution_status = 'unconfigured'` with manual instructions.
5. After Argo CD syncs and pods pass readiness, an operator records verified completion via `PATCH /api/v1/releases/rollbacks/{id}/execution` (`execution_status: "succeeded"`). Only then does the rollback transition to `executed` and update `applications.current_version`.

## Manual Fallback (Git Revert)
```bash
git log --oneline -n 10 -- helm/opsnexus/values-prod.yaml
git revert <bad-commit-sha>
git push origin master
argocd app sync opsnexus-prod
```

## Verification Status
- Separation-of-duties rollback API, honest `approved`/`unconfigured`/`executed` state machine, duplicate guard, and mocked GitHub dispatch: **TESTED LOCALLY**.
- Live Argo CD `opsnexus-demo` sync (v1): **TESTED ON K3S**.
- Live end-to-end automated `rollback.yml` dispatch -> Argo CD reconciliation: **NOT VERIFIED**.
