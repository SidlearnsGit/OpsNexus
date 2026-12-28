"""Health checks, Prometheus metrics, and Kubernetes read-only safety tests."""

from fastapi.testclient import TestClient


def test_health_and_metrics_endpoints(admin_client: TestClient) -> None:
    live = admin_client.get("/health/live")
    assert live.status_code == 200
    assert live.json()["status"] == "alive"

    ready = admin_client.get("/health/ready")
    assert ready.status_code == 200
    assert ready.json()["database"] == "ok"

    metrics = admin_client.get("/metrics")
    assert metrics.status_code == 200
    body = metrics.text
    assert "opsnexus_http_requests_total" in body
    assert "opsnexus_applications_total" in body
    assert "opsnexus_incidents_open" in body
    assert "opsnexus_kubernetes_connected 0.0" in body


def test_kubernetes_disabled_and_input_validation(admin_client: TestClient) -> None:
    status_resp = admin_client.get("/api/v1/k8s/status")
    assert status_resp.status_code == 200
    assert status_resp.json()["connected"] is False

    # Disabled cluster returns 503 honestly instead of fake data
    deps = admin_client.get("/api/v1/k8s/deployments")
    assert deps.status_code == 503

    # Path traversal / invalid DNS label blocked with 400
    bad_ns = admin_client.get("/api/v1/k8s/pods", params={"namespace": "../kube-system"})
    assert bad_ns.status_code == 400

    bad_pod = admin_client.get("/api/v1/k8s/pods/pod;rm%20-rf/logs")
    assert bad_pod.status_code == 400
