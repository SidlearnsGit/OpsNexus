"""Authentication, session management, and RBAC tests."""

from fastapi.testclient import TestClient


def test_initial_setup_login_and_logout(client: TestClient) -> None:
    status_resp = client.get("/api/v1/auth/status")
    assert status_resp.status_code == 200
    assert status_resp.json()["setup_required"] is True
    assert status_resp.json()["authenticated"] is False

    setup_resp = client.post(
        "/api/v1/auth/setup",
        json={
            "email": "admin@example.com",
            "full_name": "Platform Admin",
            "password": "Password1234!",
        },
    )
    assert setup_resp.status_code == 201
    assert setup_resp.json()["user"]["role"] == "admin"
    client.headers["X-CSRF-Token"] = setup_resp.json()["csrf_token"]

    # Second setup attempt must be rejected
    dup_resp = client.post(
        "/api/v1/auth/setup",
        json={
            "email": "attacker@example.com",
            "full_name": "Attacker",
            "password": "Password1234!",
        },
    )
    assert dup_resp.status_code == 409

    # Authenticated /me succeeds
    me_resp = client.get("/api/v1/auth/me")
    assert me_resp.status_code == 200
    assert me_resp.json()["email"] == "admin@example.com"

    # Logout revokes session
    logout_resp = client.post("/api/v1/auth/logout")
    assert logout_resp.status_code == 204
    client.headers.pop("X-CSRF-Token", None)
    assert client.get("/api/v1/auth/me").status_code == 401

    # Invalid password fails
    bad_login = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@example.com", "password": "WrongPassword!"},
    )
    assert bad_login.status_code == 401

    # Valid password succeeds
    good_login = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@example.com", "password": "Password1234!"},
    )
    assert good_login.status_code == 200
    assert good_login.json()["user"]["email"] == "admin@example.com"


def test_unauthenticated_endpoints_blocked(client: TestClient) -> None:
    for path in (
        "/api/v1/dashboard/summary",
        "/api/v1/applications",
        "/api/v1/releases",
        "/api/v1/incidents",
        "/api/v1/k8s/status",
    ):
        assert client.get(path).status_code == 401


def test_viewer_cannot_mutate(viewer_client: TestClient) -> None:
    resp = viewer_client.post(
        "/api/v1/applications",
        json={
            "name": "blocked-app",
            "environment": "staging",
            "namespace": "staging",
            "current_version": "1.0.0",
            "image_ref": "docker.io/vensid007/blocked:1.0.0",
        },
    )
    assert resp.status_code == 403
    assert viewer_client.get("/api/v1/auth/users").status_code == 403
