"""Shared pytest fixtures for OpsNexus backend tests."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def attach_csrf(client: TestClient, resp_json: dict[str, object]) -> None:
    """Attach the issued double-submit CSRF token to subsequent test client requests."""
    token = str(resp_json.get("csrf_token", ""))
    if token:
        client.headers["X-CSRF-Token"] = token


@pytest.fixture()
def client(tmp_path: Path) -> Iterator[TestClient]:
    db_file = tmp_path / "test_opsnexus.db"
    settings = Settings(
        env="test",
        db_path=str(db_file),
        backup_dir=str(tmp_path / "backups"),
        cors_origins=["http://testserver"],
        session_ttl_hours=2,
        cookie_secure=False,
        allow_initial_setup=True,
        admin_email="",
        admin_password="",
        k8s_mode="disabled",
        k8s_namespace="opsnexus",
        login_rate_limit_max=20,
        setup_rate_limit_max=20,
        metrics_token="test-metrics-secret",
    )
    app = create_app(settings)
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def admin_client(client: TestClient) -> TestClient:
    resp = client.post(
        "/api/v1/auth/setup",
        json={
            "email": "admin@opsnexus.local",
            "full_name": "Ops Admin",
            "password": "StrongPassword123!",
        },
    )
    assert resp.status_code == 201
    attach_csrf(client, resp.json())
    return client


@pytest.fixture()
def operator_client(admin_client: TestClient) -> Iterator[TestClient]:
    resp = admin_client.post(
        "/api/v1/auth/users",
        json={
            "email": "sre@opsnexus.local",
            "full_name": "Independent SRE",
            "password": "OperatorPassword123!",
            "role": "operator",
        },
    )
    assert resp.status_code == 201
    app = admin_client.app
    with TestClient(app) as op_client:
        login = op_client.post(
            "/api/v1/auth/login",
            json={"email": "sre@opsnexus.local", "password": "OperatorPassword123!"},
        )
        assert login.status_code == 200
        attach_csrf(op_client, login.json())
        yield op_client


@pytest.fixture()
def viewer_client(admin_client: TestClient) -> Iterator[TestClient]:
    resp = admin_client.post(
        "/api/v1/auth/users",
        json={
            "email": "viewer@opsnexus.local",
            "full_name": "Read Only Viewer",
            "password": "ViewerPassword123!",
            "role": "viewer",
        },
    )
    assert resp.status_code == 201
    app = admin_client.app
    with TestClient(app) as v_client:
        login = v_client.post(
            "/api/v1/auth/login",
            json={"email": "viewer@opsnexus.local", "password": "ViewerPassword123!"},
        )
        assert login.status_code == 200
        attach_csrf(v_client, login.json())
        yield v_client
