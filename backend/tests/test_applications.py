"""Application registration and CRUD tests."""

from fastapi.testclient import TestClient


def test_application_crud_and_validation(admin_client: TestClient) -> None:
    invalid = admin_client.post(
        "/api/v1/applications",
        json={
            "name": "bad name with spaces",
            "environment": "staging",
            "namespace": "INVALID_NS",
            "current_version": "1.0.0",
            "image_ref": "docker.io/vensid007/app:1.0.0",
        },
    )
    assert invalid.status_code == 422

    created = admin_client.post(
        "/api/v1/applications",
        json={
            "name": "payments-api",
            "description": "Payment processing microservice",
            "environment": "production",
            "namespace": "payments",
            "current_version": "1.2.0",
            "image_ref": "docker.io/vensid007/payments-api:1.2.0",
            "repo_url": "https://github.com/SidlearnsGit/OpsNexus",
            "health_url": "https://payments.local/health/ready",
            "deployment_status": "healthy",
            "health_status": "healthy",
            "owner_team": "fintech",
        },
    )
    assert created.status_code == 201
    app_id = created.json()["id"]

    # Duplicate name returns 409
    dup = admin_client.post(
        "/api/v1/applications",
        json={
            "name": "payments-api",
            "environment": "staging",
            "namespace": "payments",
            "current_version": "1.0.0",
            "image_ref": "docker.io/vensid007/payments-api:1.0.0",
        },
    )
    assert dup.status_code == 409

    # Direct production version update requires explicit confirmation (prevents audit bypass)
    blocked = admin_client.patch(
        f"/api/v1/applications/{app_id}",
        json={"deployment_status": "degraded", "current_version": "1.2.1"},
    )
    assert blocked.status_code == 400

    # Confirmed update succeeds
    updated = admin_client.patch(
        f"/api/v1/applications/{app_id}",
        json={
            "deployment_status": "degraded",
            "current_version": "1.2.1",
            "confirmed": True,
            "change_note": "Verified hotfix version",
        },
    )
    assert updated.status_code == 200
    assert updated.json()["deployment_status"] == "degraded"
    assert updated.json()["current_version"] == "1.2.1"

    # List & Get
    assert len(admin_client.get("/api/v1/applications").json()) == 1
    assert admin_client.get(f"/api/v1/applications/{app_id}").json()["name"] == "payments-api"

    # Delete
    deleted = admin_client.delete(f"/api/v1/applications/{app_id}")
    assert deleted.status_code == 204
    assert admin_client.get(f"/api/v1/applications/{app_id}").status_code == 404
