# End-to-End Interview Demonstration Scenario

Use this 22-step walkthrough during technical interviews. Status column honestly reflects what has been verified vs what requires live infrastructure.

| Step | Action | Verification Status |
|---|---|---|
| 1 | Start OpsNexus (local launcher or Docker Compose) | TESTED LOCALLY |
| 2 | Register a sample application (`demo-api`) in `/applications` | TESTED LOCALLY |
| 3 | Commit a controlled change to a disposable branch/app | NOT VERIFIED (v2 branch) |
| 4 | Trigger GitHub Actions (`ci.yml`) | TESTED IN CI (v1); NOT VERIFIED (v2) |
| 5 | Run automated backend/frontend tests & SAST | TESTED LOCALLY (`ruff`, `pytest`, `eslint`, `vitest`) |
| 6 | Build single immutable image & scan with Trivy + Syft SBOM | TESTED IN CI (v1 Trivy); v2 single-build + SBOM NOT VERIFIED |
| 7 | Publish immutable `sha-<7>` image to Docker Hub | TESTED IN CI (v1); v2 NOT VERIFIED |
| 8 | CI updates `helm/opsnexus/values-dev.yaml` (`[skip ci]`) | NOT VERIFIED IN CI |
| 9 | Argo CD syncs updated revision in K3s `opsnexus` namespace | TESTED ON K3S (v1); v2 NOT VERIFIED |
| 10 | Kubernetes reports pod/deployment health via read-only RBAC | TESTED ON K3S (v1); mocked API TESTED LOCALLY |
| 11 | OpsNexus `/kubernetes` & `/pipelines` display live status honestly | TESTED LOCALLY (mocked + unavailable states) |
| 12 | Inject controlled failure into disposable `demo-api` pod *(only with explicit approval)* | NOT VERIFIED |
| 13 | Prometheus detects elevated 5xx / pod restart / readiness failure | NOT VERIFIED (live v2 alerts) |
| 14 | Grafana displays error rate, latency, restarts | TESTED ON K3S VM (v1 Compose) |
| 15 | Alertmanager sends webhook notification to free local receiver | NOT VERIFIED |
| 16 | Inspect pod logs & events in `/kubernetes` or `kubectl` | TESTED ON K3S (v1) |
| 17 | Record root cause in `/incidents` with investigation notes | TESTED LOCALLY |
| 18 | Operator requests rollback to prior `deployed` release in `/releases` | TESTED LOCALLY |
| 19 | Second authorized user approves rollback (separation of duties) | TESTED LOCALLY |
| 20 | Controlled GitOps rollback (`rollback.yml` or manual `git revert`) | DISPATCH MOCK-TESTED LOCALLY; live dispatch NOT VERIFIED |
| 21 | Verify Kubernetes rollout recovery | NOT VERIFIED |
| 22 | Record verified execution via `PATCH /rollbacks/{id}/execution` & inspect `/audit` | TESTED LOCALLY |

> **Safety rule:** Never inject failures into unrelated workloads; only use a disposable demo deployment after explicit authorization.
