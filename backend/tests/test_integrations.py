"""Integration tests for Kubernetes API client & GitHub Actions service (mocked HTTP)."""

from __future__ import annotations

import httpx
import pytest

from app.config import Settings
from app.services.github import GitHubActionsService
from app.services.k8s import KubernetesClientError, ReadOnlyKubernetesService


class _DummyResponse:
    def __init__(self, status_code: int, payload: object = None, text: str = "") -> None:
        self.status_code = status_code
        self._payload = payload
        self.text = text
        self.headers: dict[str, str] = {}
        self.request = httpx.Request("GET", "https://example.test/api")

    def json(self) -> object:
        return self._payload

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise httpx.HTTPStatusError(
                f"HTTP {self.status_code}",
                request=self.request,
                response=httpx.Response(self.status_code, request=self.request),
            )


def test_github_unconfigured_honest_response() -> None:
    svc = GitHubActionsService(Settings(github_repo="", github_token=""))
    result = svc.list_workflow_runs()
    assert result["source"] == "unavailable"
    assert result["items"] == []

    dispatch = svc.dispatch_rollback_workflow(
        rollback_id=1,
        application_name="orders",
        environment="production",
        target_image_ref="docker.io/vensid007/orders:1.0.0",
        target_version="1.0.0",
        target_digest="sha256:" + "a" * 64,
        idempotency_key="rb-1-orders",
    )
    assert dispatch["execution_status"] == "unconfigured"


def test_github_dispatch_success_and_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    svc = GitHubActionsService(
        Settings(
            github_repo="SidlearnsGit/OpsNexus",
            github_dispatch_token="ghp_dispatch_test",
        )
    )

    def fake_post_204(self: httpx.Client, url: str, headers: dict, json: dict) -> _DummyResponse:
        return _DummyResponse(204)

    monkeypatch.setattr(httpx.Client, "post", fake_post_204)
    ok = svc.dispatch_rollback_workflow(
        rollback_id=2,
        application_name="orders",
        environment="production",
        target_image_ref="docker.io/vensid007/orders:1.0.0",
        target_version="1.0.0",
        target_digest="sha256:" + "b" * 64,
        idempotency_key="rb-2-orders",
    )
    assert ok["execution_status"] == "dispatched"

    def fake_post_500(self: httpx.Client, url: str, headers: dict, json: dict) -> _DummyResponse:
        return _DummyResponse(500)

    monkeypatch.setattr(httpx.Client, "post", fake_post_500)
    fail = svc.dispatch_rollback_workflow(
        rollback_id=3,
        application_name="orders",
        environment="production",
        target_image_ref="docker.io/vensid007/orders:1.0.0",
        target_version="1.0.0",
        target_digest="",
        idempotency_key="rb-3-orders",
    )
    assert fail["execution_status"] == "failed"


def test_github_live_runs_and_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    svc = GitHubActionsService(
        Settings(github_repo="SidlearnsGit/OpsNexus", github_token="ghp_test_token")
    )

    def fake_get_ok(self: httpx.Client, url: str, headers: dict, params: dict) -> _DummyResponse:
        return _DummyResponse(
            200,
            {
                "total_count": 1,
                "workflow_runs": [
                    {
                        "id": 999,
                        "name": "CI",
                        "head_branch": "master",
                        "head_sha": "abcdef1234567",
                        "status": "completed",
                        "conclusion": "success",
                        "html_url": "https://github.com/SidlearnsGit/OpsNexus/actions/runs/999",
                        "created_at": "2026-12-29T10:00:00Z",
                        "updated_at": "2026-12-29T10:02:00Z",
                        "run_started_at": "2026-12-29T10:00:00Z",
                        "event": "push",
                    }
                ],
            },
        )

    monkeypatch.setattr(httpx.Client, "get", fake_get_ok)
    ok_res = svc.list_workflow_runs()
    assert ok_res["source"] == "github_live"
    assert len(ok_res["items"]) == 1
    assert ok_res["items"][0]["id"] == 999
    assert ok_res["items"][0]["duration_seconds"] == 120

    def fake_get_err(self: httpx.Client, url: str, headers: dict, params: dict) -> _DummyResponse:
        raise httpx.ConnectError("network down")

    monkeypatch.setattr(httpx.Client, "get", fake_get_err)
    err_res = svc.list_workflow_runs()
    assert err_res["source"] == "unavailable"
    assert "unreachable" in err_res["message"].lower()


def test_k8s_connected_status_cache_and_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    client = ReadOnlyKubernetesService(
        Settings(k8s_mode="kubeconfig", k8s_status_cache_ttl_seconds=60)
    )
    from app.services import k8s as k8s_mod

    monkeypatch.setattr(
        client,
        "_resolve_config",
        lambda: (
            k8s_mod._K8sConnectionConfig(
                mode="kubeconfig",
                api_server="https://k8s.local:6443",
                headers={"Authorization": "Bearer test"},
                verify=True,
            ),
            "",
        ),
    )

    calls = {"count": 0}

    def fake_get_version(
        self: httpx.Client, url: str, params: dict | None = None
    ) -> _DummyResponse:
        calls["count"] += 1
        if url.endswith("/version"):
            return _DummyResponse(200, {"gitVersion": "v1.37.4+k3s1"})
        if url.endswith("/metrics.k8s.io/v1beta1/namespaces/opsnexus/pods"):
            return _DummyResponse(503)
        return _DummyResponse(200, {"items": []})

    monkeypatch.setattr(httpx.Client, "get", fake_get_version)
    first = client.get_status(use_cache=True)
    second = client.get_status(use_cache=True)
    assert first["connected"] is True
    assert first["state"] == "connected"
    assert second["server_version"] == "v1.37.4+k3s1"
    assert calls["count"] == 1  # TTL cache hit prevents hot-path blocking

    with pytest.raises(KubernetesClientError) as exc_info:
        client.get_pod_metrics("opsnexus")
    assert exc_info.value.status_code == 503

    def fake_get_403(self: httpx.Client, url: str, params: dict | None = None) -> _DummyResponse:
        return _DummyResponse(403)

    monkeypatch.setattr(httpx.Client, "get", fake_get_403)
    with pytest.raises(KubernetesClientError) as exc_403:
        client.list_deployments("opsnexus")
    assert exc_403.value.state == "unauthorized"
    assert exc_403.value.status_code == 403
