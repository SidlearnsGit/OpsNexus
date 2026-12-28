"""Application registration and metadata management routes."""

from __future__ import annotations

import sqlite3
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status

from app.config import Settings
from app.db import get_connection, utc_now_iso
from app.deps import get_current_user, get_settings, require_operator
from app.schemas import (
    ApplicationCreate,
    ApplicationResponse,
    ApplicationUpdate,
    UserResponse,
)

router = APIRouter(prefix="/api/v1/applications", tags=["applications"])


def row_to_application(row: sqlite3.Row) -> ApplicationResponse:
    return ApplicationResponse(
        id=row["id"],
        name=row["name"],
        description=row["description"],
        environment=row["environment"],
        namespace=row["namespace"],
        current_version=row["current_version"],
        image_ref=row["image_ref"],
        repo_url=row["repo_url"],
        health_url=row["health_url"],
        deployment_status=row["deployment_status"],
        health_status=row["health_status"],
        owner_team=row["owner_team"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


@router.get("", response_model=list[ApplicationResponse])
def list_applications(
    settings: Annotated[Settings, Depends(get_settings)],
    _: Annotated[UserResponse, Depends(get_current_user)],
) -> list[ApplicationResponse]:
    with get_connection(settings.db_path) as conn:
        rows = conn.execute("SELECT * FROM applications ORDER BY name ASC").fetchall()
    return [row_to_application(r) for r in rows]


@router.get("/{application_id}", response_model=ApplicationResponse)
def get_application(
    application_id: int,
    settings: Annotated[Settings, Depends(get_settings)],
    _: Annotated[UserResponse, Depends(get_current_user)],
) -> ApplicationResponse:
    with get_connection(settings.db_path) as conn:
        row = conn.execute("SELECT * FROM applications WHERE id = ?", (application_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Application not found")
    return row_to_application(row)


@router.post("", response_model=ApplicationResponse, status_code=status.HTTP_201_CREATED)
def create_application(
    payload: ApplicationCreate,
    settings: Annotated[Settings, Depends(get_settings)],
    user: Annotated[UserResponse, Depends(require_operator)],
) -> ApplicationResponse:
    now = utc_now_iso()
    with get_connection(settings.db_path) as conn:
        try:
            cursor = conn.execute(
                """
                INSERT INTO applications (
                    name, description, environment, namespace, current_version,
                    image_ref, repo_url, health_url, deployment_status, health_status,
                    owner_team, created_by, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    payload.name,
                    payload.description.strip(),
                    payload.environment,
                    payload.namespace,
                    payload.current_version.strip(),
                    payload.image_ref,
                    payload.repo_url,
                    payload.health_url,
                    payload.deployment_status,
                    payload.health_status,
                    payload.owner_team.strip(),
                    user.id,
                    now,
                    now,
                ),
            )
        except sqlite3.IntegrityError as exc:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An application with this name already exists.",
            ) from exc
        row = conn.execute(
            "SELECT * FROM applications WHERE id = ?", (cursor.lastrowid,)
        ).fetchone()
    return row_to_application(row)


@router.patch("/{application_id}", response_model=ApplicationResponse)
def update_application(
    application_id: int,
    payload: ApplicationUpdate,
    settings: Annotated[Settings, Depends(get_settings)],
    _: Annotated[UserResponse, Depends(require_operator)],
) -> ApplicationResponse:
    updates = payload.model_dump(exclude_unset=True, exclude_none=True)
    if not updates:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No fields provided for update.",
        )

    allowed_columns = {
        "description",
        "environment",
        "namespace",
        "current_version",
        "image_ref",
        "repo_url",
        "health_url",
        "deployment_status",
        "health_status",
        "owner_team",
    }
    assignments = []
    values: list[object] = []
    for key, val in updates.items():
        if key in allowed_columns:
            assignments.append(f"{key} = ?")
            values.append(val.strip() if isinstance(val, str) else val)

    assignments.append("updated_at = ?")
    values.append(utc_now_iso())
    values.append(application_id)

    with get_connection(settings.db_path) as conn:
        existing = conn.execute(
            "SELECT id FROM applications WHERE id = ?", (application_id,)
        ).fetchone()
        if existing is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Application not found"
            )
        query = f"UPDATE applications SET {', '.join(assignments)} WHERE id = ?"  # noqa: S608
        conn.execute(query, tuple(values))
        row = conn.execute("SELECT * FROM applications WHERE id = ?", (application_id,)).fetchone()
    return row_to_application(row)


@router.delete("/{application_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_application(
    application_id: int,
    settings: Annotated[Settings, Depends(get_settings)],
    _: Annotated[UserResponse, Depends(require_operator)],
) -> None:
    with get_connection(settings.db_path) as conn:
        cursor = conn.execute("DELETE FROM applications WHERE id = ?", (application_id,))
        if cursor.rowcount == 0:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Application not found"
            )
