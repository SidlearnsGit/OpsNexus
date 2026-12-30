"""Tests for /docs CSP fix and integrated /api/v1/observability endpoints."""

from __future__ import annotations

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.services.observability import build_observability_summary


def test_docs_csp_allows_swagger_ui_while_api_stays_strict(client: TestClient) -> None:
    docs = client.get("/docs")
    assert docs.status_code == 200
    assert "https://cdn.jsdelivr.net" in docs.headers["Content-Security-Policy"]

    api = client.get("/health/live")
    assert api.status_code == 200
    assert "https://cdn.jsdelivr.net" not in api.headers["Content-Security-Policy"]
    assert "script-src 'self'" in api.headers["Content-Security-Policy"]


def test_observability_summary_and_raw_rbac(
    admin_client: TestClient, viewer_client: TestClient
) -> None:
    summary_resp = admin_client.get("/api/v1/observability/summary")
    assert summary_resp.status_code == 200
    body = summary_resp.json()
    assert body["source"] == "builtin_registry"
    assert body["metrics"]["requests_total"] >= 1
    assert body["metrics"]["database_ready"] is True
    assert len(body["metrics"]["latency_buckets"]) >= 5
    rule_names = {r["name"] for r in body["alerts"]["rules"]}
    assert "OpsNexusDatabaseNotReady" in rule_names
    assert "OpsNexusKubernetesDisconnected" in rule_names
    assert body["integrations"]["prometheus"]["status"] == "unconfigured"
    assert body["integrations"]["grafana"]["status"] == "unconfigured"

    # Operator/admin can inspect raw Prometheus text inside the app
    raw_ok = admin_client.get("/api/v1/observability/raw")
    assert raw_ok.status_code == 200
    assert "opsnexus_http_requests_total" in raw_ok.text

    # Viewers cannot pull raw Prometheus exposition text
    assert viewer_client.get("/api/v1/observability/raw").status_code == 403


def test_observability_external_probes_mocked(
    tmp_path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.db import init_db

    db_file = str(tmp_path / "obs.db")
    init_db(db_file)
    cfg = Settings(
        db_path=db_file,
        prometheus_url="http://prom.local:9090",
        alertmanager_url="http://am.local:9093",
        grafana_url="http://graf.local:3000",
    )

    class _FakeResp:
        def __init__(self, payload: object) -> None:
            self._payload = payload

        def raise_for_status(self) -> None:
            return None

        def json(self) -> object:
            return self._payload

    def fake_get(self: httpx.Client, url: str) -> _FakeResp:
        if "9090/api/v1/alerts" in url:
            return _FakeResp(
                {
                    "data": {
                        "alerts": [
                            {
                                "labels": {"alertname": "HighErr", "severity": "high"},
                                "state": "firing",
                                "annotations": {"summary": "5xx spike"},
                                "activeAt": "2026-12-30T00:00:00Z",
                            }
                        ]
                    }
                }
            )
        if "9093/api/v2/alerts" in url:
            return _FakeResp(
                [
                    {
                        "labels": {"alertname": "HighErr", "severity": "high"},
                        "status": {"state": "active"},
                        "annotations": {"summary": "Routed alert"},
                        "startsAt": "2026-12-30T00:00:00Z",
                    }
                ]
            )
        return _FakeResp({"database": "ok"})

    monkeypatch.setattr(httpx.Client, "get", fake_get)
    result = build_observability_summary(cfg, k8s_connected=True)
    assert result["integrations"]["prometheus"]["status"] == "connected"
    assert len(result["integrations"]["prometheus"]["alerts"]) == 1
    assert result["integrations"]["alertmanager"]["status"] == "connected"
    assert result["integrations"]["grafana"]["status"] == "connected"
    assert result["integrations"]["grafana"]["dashboard_url"].endswith("/d/opsnexus-overview")
