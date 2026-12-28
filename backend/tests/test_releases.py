"""Release tracking and human-approved rollback tests."""

from fastapi.testclient import TestClient


def test_release_and_rollback_approval_workflow(admin_client: TestClient) -> None:
    app_resp = admin_client.post(
        "/api/v1/applications",
        json={
            "name": "orders-api",
            "environment": "production",
            "namespace": "orders",
            "current_version": "1.0.0",
            "image_ref": "docker.io/vensid007/orders:1.0.0",
            "deployment_status": "healthy",
            "health_status": "healthy",
        },
    )
    app_id = app_resp.json()["id"]

    rel_v1 = admin_client.post(
        "/api/v1/releases",
        json={
            "application_id": app_id,
            "version": "1.0.0",
            "image_ref": "docker.io/vensid007/orders:1.0.0",
            "environment": "production",
            "commit_sha": "abcdef1",
            "status": "deployed",
            "notes": "Initial stable release",
        },
    )
    assert rel_v1.status_code == 201
    rel_v1_id = rel_v1.json()["id"]

    rel_v2 = admin_client.post(
        "/api/v1/releases",
        json={
            "application_id": app_id,
            "version": "1.1.0",
            "image_ref": "docker.io/vensid007/orders:1.1.0",
            "environment": "production",
            "commit_sha": "1234567",
            "status": "pending",
        },
    )
    rel_v2_id = rel_v2.json()["id"]

    # Production status change requires explicit confirmation
    unconfirmed = admin_client.patch(
        f"/api/v1/releases/{rel_v2_id}/status",
        json={"status": "deployed", "confirmed": False},
    )
    assert unconfirmed.status_code == 400

    confirmed = admin_client.patch(
        f"/api/v1/releases/{rel_v2_id}/status",
        json={"status": "deployed", "confirmed": True, "notes": "Promoted after smoke tests"},
    )
    assert confirmed.status_code == 200
    assert admin_client.get(f"/api/v1/applications/{app_id}").json()["current_version"] == "1.1.0"

    # Request rollback to v1.0.0
    rb = admin_client.post(
        "/api/v1/releases/rollbacks",
        json={
            "application_id": app_id,
            "target_release_id": rel_v1_id,
            "reason": "Elevated 5xx error rate after v1.1.0 rollout",
        },
    )
    assert rb.status_code == 201
    rb_id = rb.json()["id"]
    assert rb.json()["status"] == "pending_approval"

    # Reject missing explicit confirmation
    blocked = admin_client.post(
        f"/api/v1/releases/rollbacks/{rb_id}/decision",
        json={"decision": "approve", "decision_note": "Approved", "confirmed": False},
    )
    assert blocked.status_code == 400

    # Approve rollback
    approved = admin_client.post(
        f"/api/v1/releases/rollbacks/{rb_id}/decision",
        json={
            "decision": "approve",
            "decision_note": "Rollback verified with on-call SRE",
            "confirmed": True,
        },
    )
    assert approved.status_code == 200
    assert approved.json()["status"] == "executed"
    assert admin_client.get(f"/api/v1/applications/{app_id}").json()["current_version"] == "1.0.0"

    # Cannot decide twice
    twice = admin_client.post(
        f"/api/v1/releases/rollbacks/{rb_id}/decision",
        json={"decision": "reject", "decision_note": "Too late", "confirmed": True},
    )
    assert twice.status_code == 409
