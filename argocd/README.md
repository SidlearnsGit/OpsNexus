# Argo CD GitOps Setup & Rollback (Private K3s Cluster)

## 1. Install Argo CD (free, open-source, private ClusterIP)

```bash
kubectl create namespace argocd
kubectl apply -n argocd -f https://raw.githubusercontent.com/argoproj/argo-cd/stable/manifests/install.yaml
kubectl -n argocd rollout status deploy/argocd-server
```

Do **not** change `argocd-server` to `LoadBalancer` or expose it via a public Ingress. Access it privately via port-forwarding:

```bash
kubectl -n argocd port-forward svc/argocd-server 8443:443
```

Retrieve the initial admin password (never commit or paste into logs):

```bash
kubectl -n argocd get secret argocd-initial-admin-secret -o jsonpath="{.data.password}" | base64 -d; echo
```

## 2. Deploy OpsNexus via GitOps

1. Confirm `repoURL` (`https://github.com/SidlearnsGit/OpsNexus`) and `targetRevision` (`master`, or `main` if renamed) in `argocd/application.yaml` and `argocd/appproject.yaml`.
2. Ensure `opsnexus-secrets` exists in namespace `opsnexus` if you want env-bootstrapped admin creds (optional; otherwise the UI Setup screen handles first admin creation).
3. If you previously deployed Phase 4 manually (`helm upgrade --install opsnexus -n opsnexus`), uninstall it first so two backend deployments do not run side by side:
   ```bash
   helm -n opsnexus uninstall opsnexus
   ```
4. Apply the least-privilege `AppProject` and `Application`:

```bash
kubectl apply -f argocd/appproject.yaml
kubectl apply -f argocd/application.yaml
```

## 3. Verify Drift Detection & Self-Healing

```bash
# Manually tamper with replicas in K3s
kubectl -n opsnexus scale deploy/opsnexus-demo-frontend --replicas=3

# Watch Argo CD detect OutOfSync drift and revert back to Git state (selfHeal: true)
kubectl -n argocd get application opsnexus-demo -w
```

## 4. GitOps Rollback Procedure

Because Git is the source of truth, roll back by reverting the Git commit (preferred):

```bash
git revert <bad-commit-sha>
git push origin master # or 'main' if renamed
```

For an emergency manual rollback inside Argo CD (temporarily disabling auto-sync):

```bash
kubectl -n argocd patch app opsnexus-demo --type merge -p '{"spec":{"syncPolicy":{"automated":null}}}'
argocd app history opsnexus-demo
argocd app rollback opsnexus-demo <revision-id>
# Re-enable auto-sync after Git is corrected!
```
