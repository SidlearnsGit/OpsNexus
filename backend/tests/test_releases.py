"""Release tracking, transition policies, and human-approved rollback tests."""

from fastapi.testclient import TestClient


def test_release_and_rollback_approval_workflow(
    admin_client: TestClient, operator_client: TestClient
) -> None:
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

    # Production release created directly as deployed requires explicit confirmation
    unconfirmed_post = admin_client.post(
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
    assert unconfirmed_post.status_code == 400

    rel_v1 = admin_client.post(
        "/api/v1/releases",
        json={
            "application_id": app_id,
            "version": "1.0.0",
            "image_ref": "docker.io/vensid007/orders:1.0.0",
            "environment": "production",
            "commit_sha": "abcdef1",
            "status": "deployed",
            "confirmed": True,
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

    # Request rollback to v1.0.0 as admin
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

    # Duplicate pending rollback request blocked
    dup_rb = admin_client.post(
        "/api/v1/releases/rollbacks",
        json={
            "application_id": app_id,
            "target_release_id": rel_v1_id,
            "reason": "Duplicate rollback attempt",
        },
    )
    assert dup_rb.status_code == 409

    # Self-approval blocked by separation of duties
    self_approve = admin_client.post(
        f"/api/v1/releases/rollbacks/{rb_id}/decision",
        json={"decision": "approve", "decision_note": "Self-approved", "confirmed": True},
    )
    assert self_approve.status_code == 403

    # Reject missing explicit confirmation even for independent approver
    blocked = operator_client.post(
        f"/api/v1/releases/rollbacks/{rb_id}/decision",
        json={"decision": "approve", "decision_note": "Approved", "confirmed": False},
    )
    assert blocked.status_code == 400

    # Approve rollback as independent operator -> status='approved' (NOT fake 'executed')
    approved = operator_client.post(
        f"/api/v1/releases/rollbacks/{rb_id}/decision",
        json={
            "decision": "approve",
            "decision_note": "Rollback verified with on-call SRE",
            "confirmed": True,
        },
    )
    assert approved.status_code == 200
    assert approved.json()["status"] == "approved"
    assert approved.json()["execution_status"] == "unconfigured"
    # App version must NOT change until verified rollout execution is recorded
    assert admin_client.get(f"/api/v1/applications/{app_id}").json()["current_version"] == "1.1.0"

    # Cannot decide twice
    twice = operator_client.post(
        f"/api/v1/releases/rollbacks/{rb_id}/decision",
        json={"decision": "reject", "decision_note": "Too late", "confirmed": True},
    )
    assert twice.status_code == 409

    # Record verified execution outcome -> now transitions to 'executed' and updates app version
    executed = operator_client.patch(
        f"/api/v1/releases/rollbacks/{rb_id}/execution",
        json={
            "execution_status": "succeeded",
            "execution_note": "Argo CD synced revision 14 and pods passed readiness probe.",
        },
    )
    assert executed.status_code == 200
    assert executed.json()["status"] == "executed"
    assert executed.json()["execution_status"] == "succeeded"
    assert admin_client.get(f"/api/v1/applications/{app_id}").json()["current_version"] == "1.0.0"
