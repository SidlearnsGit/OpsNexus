# OpsNexus Troubleshooting Runbook

Safe, repeatable failure drills and diagnosis steps for K3s / Kubernetes operations.
All commands below assume namespace `opsnexus`.

## 1. CrashLoopBackOff

**Symptoms:** Pod repeatedly starts, exits with non-zero code, and enters `CrashLoopBackOff`.

**Simulate safely:**
```bash
helm -n opsnexus upgrade opsnexus helm/opsnexus --reuse-values \
  --set backend.config.dbPath=/nonexistent-ro-dir/opsnexus.db
```

**Diagnose:**
```bash
kubectl -n opsnexus get pods
kubectl -n opsnexus describe pod -l app.kubernetes.io/name=opsnexus-backend
kubectl -n opsnexus logs -l app.kubernetes.io/name=opsnexus-backend --previous --tail=50
```

**Recover:**
```bash
helm -n opsnexus rollback opsnexus
```

## 2. ImagePullBackOff

**Symptoms:** Pod stuck in `ErrImagePull` or `ImagePullBackOff`.

**Simulate safely:**
```bash
helm -n opsnexus upgrade opsnexus helm/opsnexus --reuse-values \
  --set backend.image.tag=does-not-exist
```

**Diagnose:**
```bash
kubectl -n opsnexus describe pod -l app.kubernetes.io/name=opsnexus-backend | grep -A 10 Events
```

Check: image name/tag typo, registry visibility (public vs `imagePullSecrets`), or DNS/network access from the K3s VM.

**Recover:**
```bash
helm -n opsnexus rollback opsnexus
```

## 3. Failed Readiness Probe

**Symptoms:** Pod is `Running` (`0/1 Ready`), not receiving Service traffic.

**Diagnose:**
```bash
kubectl -n opsnexus describe pod -l app.kubernetes.io/name=opsnexus-backend | grep -A 8 Readiness
kubectl -n opsnexus exec -it deploy/opsnexus-backend -- \
  python -c "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8000/health/ready').read())"
```

**Common causes:** SQLite PVC unmounted/full, permissions mismatch (`fsGroup: 10001`), or slow startup.

**Recover:** Fix PVC/ConfigMap or roll back the bad revision, then verify `kubectl -n opsnexus get endpoints`.

## 4. Database Connection Failure

**Symptoms:** `/health/ready` returns `503 {"status":"not_ready","database":"unreachable"}`.

**Diagnose:**
```bash
kubectl -n opsnexus get pvc
kubectl -n opsnexus describe pvc opsnexus-data
kubectl -n opsnexus logs -l app.kubernetes.io/name=opsnexus-backend --tail=50
```

**Common causes:**
- `OPSNEXUS_DB_PATH` points to an unmounted directory or read-only filesystem.
- Disk full on the K3s VM (`df -h`).
- Two backend replicas competing for a `ReadWriteOnce` SQLite file (always keep `replicas: 1` and `maxSurge: 0`).

**Recover:** Free disk space, verify `fsGroup: 10001`, ensure `replicas: 1`, and restart rollout.

## 5. Incorrect Configuration

**Symptoms:** CORS errors in browser, cookies rejected over HTTP, or K8s tab shows `disconnected`.

**Diagnose:**
```bash
kubectl -n opsnexus get configmap opsnexus-config -o yaml
kubectl -n opsnexus get secret opsnexus-secrets -o jsonpath='{.data}' | jq 'keys'
```

**Checklist:**
- `OPSNEXUS_CORS_ORIGINS` matches exact frontend origin.
- `OPSNEXUS_COOKIE_SECURE` is `"false"` on plain HTTP localhost/port-forward and `"true"` only behind HTTPS.
- `OPSNEXUS_K8S_MODE` is `"in_cluster"` inside K3s.

**Recover:** Update `values-*.yaml` in Git, commit, push (Argo CD syncs) or run `helm upgrade`.

## 6. Failed Deployment (Rollout Stuck)

**Diagnose:**
```bash
kubectl -n opsnexus rollout status deploy/opsnexus-backend --timeout=60s
kubectl -n opsnexus get events --sort-by='.lastTimestamp' | tail -n 20
kubectl -n opsnexus get replicasets
```

**Common causes:** Insufficient CPU/memory requests on node, `ReadWriteOnce` PVC multi-attach, or failing readiness probe preventing rollout completion.

**Recover:**
```bash
kubectl -n opsnexus rollout undo deploy/opsnexus-backend
# or via Helm:
helm -n opsnexus rollback opsnexus
```

## 7. Application Rollback (Verified End-to-End)

1. Log in to **OpsNexus → Releases**.
2. Locate the previous stable release and click **Request Rollback**.
3. Record the rollback reason (audit trail).
4. In the **Rollback Approval Queue**, enter a decision note, check the explicit human confirmation checkbox, and click **Approve & Roll Back**.
5. Execute the actual cluster rollback via Git revert (Argo CD) or `helm -n opsnexus rollback opsnexus <rev>`.
6. Verify `/health/ready` returns `200`, Prometheus alerts clear, and log the resolution in **OpsNexus → Incidents**.
