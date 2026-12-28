"""Shared pytest fixtures for OpsNexus backend tests."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


@pytest.fixture()
def client(tmp_path: Path) -> Iterator[TestClient]:
    db_file = tmp_path / "test_opsnexus.db"
    settings = Settings(
        env="test",
        db_path=str(db_file),
        cors_origins=["http://testserver"],
        session_ttl_hours=2,
        cookie_secure=False,
        allow_initial_setup=True,
        admin_email="",
        admin_password="",
        k8s_mode="disabled",
        k8s_namespace="opsnexus",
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
    return client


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
        yield v_client
