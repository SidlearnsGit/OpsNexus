# OpsNexus Troubleshooting Runbook (10 Operational Scenarios)

Exact diagnostic commands and expected results for common production failures.

## 1. `ImagePullBackOff`
```bash
kubectl -n opsnexus describe pod <pod-name> | grep -A 10 Events
```
Expected: Shows pull error (missing tag, private repo auth, or DNS/registry outage). Fix image tag in Helm values (immutable `sha-<7>`), or configure `imagePullSecrets`.

## 2. `CrashLoopBackOff`
```bash
kubectl -n opsnexus logs <pod-name> --previous --tail=100
kubectl -n opsnexus describe pod <pod-name>
```
Expected: Previous container traceback or OOMKilled exit code (`137`). Check env vars, SQLite permissions (`UID 10001`), and memory limits.

## 3. Failed Readiness Probe
```bash
kubectl -n opsnexus exec deploy/opsnexus-demo-backend -- \
  python -c "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8000/health/ready').read())"
```
Expected: `{"status":"ready","database":"ok"}`. If 503, inspect `/data` PVC mount and SQLite integrity.

## 4. Failed Deployment
```bash
kubectl -n opsnexus rollout status deploy/opsnexus-demo-backend --timeout=60s
kubectl -n opsnexus get events --sort-by=.lastTimestamp | tail -n 20
```
Expected: Rollout reports `successfully rolled out`, or surfaces scheduling/probe/quota failure.

## 5. Service Connectivity Failure
```bash
kubectl -n opsnexus get endpoints opsnexus-demo-backend
kubectl -n opsnexus get networkpolicy
```
Expected: Endpoint shows pod IP `:8000`. If blocked, verify `NetworkPolicy` labels match `app.kubernetes.io/name` and `app.kubernetes.io/instance`.

## 6. Database Persistence Failure
```bash
kubectl -n opsnexus get pvc
./scripts/backup-sqlite.sh
```
Expected: PVC status `Bound`. If corrupted, stop backend and run `./scripts/restore-sqlite.sh <backup.db> <target.db>` (never raw `cp` an active WAL DB).

## 7. High CPU / Memory Usage
```bash
kubectl -n opsnexus top pods
```
Expected: Backend within `512Mi` / `500m`, frontend within `128Mi` / `200m`. On Rocky Linux 9 K3s, verify `firewalld` trusts `10.42.0.0/16` & `10.43.0.0/16` if `metrics-server` reports `no route to host :10250`.

## 8. Failed GitHub Actions Workflow
```bash
# Inspect live runs in OpsNexus UI (/pipelines) or GitHub CLI:
gh run list --limit 5
gh run view <run-id> --log-failed
```
Expected: Identifies failing stage (ruff, pytest, Bandit, npm audit, Hadolint, ShellCheck, Trivy, or Docker Hub push).

## 9. Argo CD `OutOfSync`
```bash
kubectl -n argocd get applications.argoproj.io
argocd app diff opsnexus-demo
```
Expected: Shows exact Helm/Kubernetes diff between Git and cluster. Note: `opsnexus-prod` uses manual sync + `Prune=false` intentionally.

## 10. Rollback Failure
```bash
# Check OpsNexus Audit Log (/audit) and rollback execution_error on /releases
git log --oneline -n 5 -- helm/opsnexus/values-prod.yaml
```
Expected: If `OPSNEXUS_GITHUB_DISPATCH_TOKEN` is unconfigured or dispatch fails, OpsNexus stays in `approved` state (never fakes `executed`). Execute manual fallback `git revert <bad-sha> && git push` and sync Argo CD.
