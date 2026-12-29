"""Security regression tests: CSRF, rate limits, setup race, policies, audit & headers."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def test_security_headers_present(client: TestClient) -> None:
    resp = client.get("/health/live")
    assert resp.status_code == 200
    assert "Content-Security-Policy" in resp.headers
    assert resp.headers["X-Content-Type-Options"] == "nosniff"
    assert resp.headers["X-Frame-Options"] == "DENY"
    assert "X-Request-ID" in resp.headers


def test_csrf_and_origin_enforcement(admin_client: TestClient) -> None:
    saved_csrf = admin_client.headers.pop("X-CSRF-Token")
    try:
        missing = admin_client.post(
            "/api/v1/applications",
            json={
                "name": "csrf-blocked",
                "environment": "staging",
                "namespace": "staging",
                "current_version": "1.0.0",
                "image_ref": "docker.io/vensid007/csrf:1.0.0",
            },
        )
        assert missing.status_code == 403

        bad_origin = admin_client.post(
            "/api/v1/applications",
            headers={"X-CSRF-Token": saved_csrf, "Origin": "https://evil.example"},
            json={
                "name": "origin-blocked",
                "environment": "staging",
                "namespace": "staging",
                "current_version": "1.0.0",
                "image_ref": "docker.io/vensid007/origin:1.0.0",
            },
        )
        assert bad_origin.status_code == 403
    finally:
        admin_client.headers["X-CSRF-Token"] = saved_csrf


def test_login_rate_limiting(tmp_path: Path) -> None:
    settings = Settings(
        env="test",
        db_path=str(tmp_path / "rl.db"),
        cors_origins=["http://testserver"],
        cookie_secure=False,
        allow_initial_setup=True,
        k8s_mode="disabled",
        login_rate_limit_max=3,
        login_rate_limit_window_seconds=60,
    )
    app = create_app(settings)
    with TestClient(app) as c:
        c.post(
            "/api/v1/auth/setup",
            json={
                "email": "admin@opsnexus.local",
                "full_name": "Admin",
                "password": "StrongPassword123!",
            },
        )
        statuses = [
            c.post(
                "/api/v1/auth/login",
                json={"email": "admin@opsnexus.local", "password": "WrongPassword!"},
            ).status_code
            for _ in range(4)
        ]
        assert statuses[:3] == [401, 401, 401]
        assert statuses[3] == 429


def test_concurrent_initial_setup_creates_only_one_admin(tmp_path: Path) -> None:
    settings = Settings(
        env="test",
        db_path=str(tmp_path / "race.db"),
        cors_origins=["http://testserver"],
        cookie_secure=False,
        allow_initial_setup=True,
        k8s_mode="disabled",
        setup_rate_limit_max=20,
    )
    app = create_app(settings)

    # Warm up schema once via lifespan before concurrent setup requests
    with TestClient(app):
        def attempt(idx: int) -> int:
            c = TestClient(app)
            return c.post(
                "/api/v1/auth/setup",
                json={
                    "email": f"admin{idx}@opsnexus.local",
                    "full_name": f"Admin {idx}",
                    "password": "StrongPassword123!",
                },
            ).status_code

        with ThreadPoolExecutor(max_workers=6) as pool:
            results = list(pool.map(attempt, range(6)))

    assert results.count(201) == 1
    assert all(code in {201, 409} for code in results)


def test_invalid_rollback_target_and_release_transitions(admin_client: TestClient) -> None:
    app_resp = admin_client.post(
        "/api/v1/applications",
        json={
            "name": "checkout-api",
            "environment": "staging",
            "namespace": "checkout",
            "current_version": "1.0.0",
            "image_ref": "docker.io/vensid007/checkout:1.0.0",
        },
    )
    app_id = app_resp.json()["id"]

    failed_rel = admin_client.post(
        "/api/v1/releases",
        json={
            "application_id": app_id,
            "version": "1.1.0",
            "image_ref": "docker.io/vensid007/checkout:1.1.0",
            "environment": "staging",
            "status": "failed",
        },
    )
    failed_id = failed_rel.json()["id"]

    # Cannot transition failed release directly to rolled_back
    bad_transition = admin_client.patch(
        f"/api/v1/releases/{failed_id}/status",
        json={"status": "rolled_back", "confirmed": True},
    )
    assert bad_transition.status_code == 409

    # Cannot request rollback to a failed release
    bad_rb = admin_client.post(
        "/api/v1/releases/rollbacks",
        json={
            "application_id": app_id,
            "target_release_id": failed_id,
            "reason": "Invalid rollback target test",
        },
    )
    assert bad_rb.status_code == 400


def test_incident_status_filter_validation(admin_client: TestClient) -> None:
    resp = admin_client.get("/api/v1/incidents", params={"status": "not_a_real_status"})
    assert resp.status_code == 422


def test_user_update_deactivation_and_password_change(
    admin_client: TestClient, viewer_client: TestClient
) -> None:
    users = admin_client.get("/api/v1/auth/users").json()
    viewer = next(u for u in users if u["email"] == "viewer@opsnexus.local")

    # Viewer changes own password
    pw_change = viewer_client.post(
        "/api/v1/auth/change-password",
        json={
            "current_password": "ViewerPassword123!",
            "new_password": "NewViewerPassword456!",
        },
    )
    assert pw_change.status_code == 204

    # Admin promotes and then deactivates viewer (sessions revoked immediately)
    promoted = admin_client.patch(
        f"/api/v1/auth/users/{viewer['id']}",
        json={"role": "operator"},
    )
    assert promoted.status_code == 200
    assert promoted.json()["role"] == "operator"

    deactivated = admin_client.patch(
        f"/api/v1/auth/users/{viewer['id']}",
        json={"is_active": False},
    )
    assert deactivated.status_code == 200
    assert viewer_client.get("/api/v1/auth/me").status_code == 401


def test_audit_log_records_events_without_secrets(admin_client: TestClient) -> None:
    admin_client.post(
        "/api/v1/applications",
        json={
            "name": "audit-check-api",
            "environment": "staging",
            "namespace": "audit",
            "current_version": "0.1.0",
            "image_ref": "docker.io/vensid007/audit:0.1.0",
        },
    )
    logs_resp = admin_client.get("/api/v1/audit", params={"limit": 50})
    assert logs_resp.status_code == 200
    logs = logs_resp.json()
    actions = {entry["action"] for entry in logs}
    assert "auth.setup" in actions
    assert "application.create" in actions
    serialized = str(logs)
    assert "StrongPassword123!" not in serialized
    assert "password_hash" not in serialized
