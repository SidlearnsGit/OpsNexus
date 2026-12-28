"""Incident management, investigation notes, and dashboard tests."""

from fastapi.testclient import TestClient


def test_incident_lifecycle_and_dashboard(admin_client: TestClient) -> None:
    app_resp = admin_client.post(
        "/api/v1/applications",
        json={
            "name": "edge-gateway",
            "environment": "staging",
            "namespace": "edge",
            "current_version": "0.5.0",
            "image_ref": "docker.io/vensid007/edge:0.5.0",
            "deployment_status": "degraded",
            "health_status": "degraded",
        },
    )
    app_id = app_resp.json()["id"]

    inc = admin_client.post(
        "/api/v1/incidents",
        json={
            "title": "Readiness probe failing on edge-gateway",
            "severity": "high",
            "application_id": app_id,
            "summary": "Pod returns 503 on /health/ready after config change.",
        },
    )
    assert inc.status_code == 201
    inc_id = inc.json()["id"]
    assert inc.json()["status"] == "open"

    note = admin_client.post(
        f"/api/v1/incidents/{inc_id}/notes",
        json={"body": "Checked pod logs; DB path env var had a typo."},
    )
    assert note.status_code == 201

    dash = admin_client.get("/api/v1/dashboard/summary")
    assert dash.status_code == 200
    summary = dash.json()
    assert summary["applications_total"] == 1
    assert summary["applications_degraded"] == 1
    assert summary["open_incidents_total"] == 1
    assert summary["open_incidents_by_severity"]["high"] == 1

    resolved = admin_client.patch(
        f"/api/v1/incidents/{inc_id}",
        json={
            "status": "resolved",
            "resolution": "Reverted ConfigMap typo and verified readiness probe green.",
        },
    )
    assert resolved.status_code == 200
    assert resolved.json()["resolved_at"] is not None
    assert len(resolved.json()["notes"]) == 1

    dash_after = admin_client.get("/api/v1/dashboard/summary").json()
    assert dash_after["open_incidents_total"] == 0
