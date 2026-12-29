"""Application registration and metadata management routes with audit protection."""

from __future__ import annotations

import sqlite3
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from app.config import Settings
from app.db import get_connection, utc_now_iso
from app.deps import get_client_ip, get_current_user, get_settings, require_operator
from app.schemas import (
    ApplicationCreate,
    ApplicationResponse,
    ApplicationUpdate,
    Environment,
    UserResponse,
)
from app.services.audit import record_audit_event

router = APIRouter(prefix="/api/v1/applications", tags=["applications"])

_SORT_MAP = {
    "name_asc": "name ASC",
    "name_desc": "name DESC",
    "updated_desc": "updated_at DESC",
    "created_desc": "created_at DESC",
}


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
    environment: Annotated[Environment | None, Query()] = None,
    search: Annotated[str | None, Query(max_length=100)] = None,
    sort: Annotated[
        Literal["name_asc", "name_desc", "updated_desc", "created_desc"], Query()
    ] = "name_asc",
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[ApplicationResponse]:
    clauses: list[str] = []
    params: list[object] = []
    if environment:
        clauses.append("environment = ?")
        params.append(environment)
    if search and search.strip():
        like = f"%{search.strip()}%"
        clauses.append("(name LIKE ? OR description LIKE ? OR owner_team LIKE ?)")
        params.extend([like, like, like])
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    order_by = _SORT_MAP[sort]
    params.extend([limit, offset])

    with get_connection(settings.db_path) as conn:
        # Column names/sort clause come strictly from static allowlists; values are parameterized.
        query = (
            f"SELECT * FROM applications {where} "  # noqa: S608  # nosec B608
            f"ORDER BY {order_by} LIMIT ? OFFSET ?"
        )
        rows = conn.execute(query, tuple(params)).fetchall()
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
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    user: Annotated[UserResponse, Depends(require_operator)],
) -> ApplicationResponse:
    now = utc_now_iso()
    client_ip = get_client_ip(request, settings)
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
        record_audit_event(
            conn,
            action="application.create",
            resource_type="application",
            resource_id=row["id"],
            result="success",
            actor_id=user.id,
            actor_email=user.email,
            details={"name": row["name"], "environment": row["environment"]},
            ip_address=client_ip,
        )
    return row_to_application(row)


@router.patch("/{application_id}", response_model=ApplicationResponse)
def update_application(
    application_id: int,
    payload: ApplicationUpdate,
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    user: Annotated[UserResponse, Depends(require_operator)],
) -> ApplicationResponse:
    raw_updates = payload.model_dump(exclude_unset=True, exclude_none=True)
    confirmed = bool(raw_updates.pop("confirmed", False))
    change_note = str(raw_updates.pop("change_note", "") or "").strip()

    if not raw_updates:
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
    release_state_fields = {"current_version", "image_ref"}
    client_ip = get_client_ip(request, settings)

    with get_connection(settings.db_path) as conn:
        existing = conn.execute(
            "SELECT * FROM applications WHERE id = ?", (application_id,)
        ).fetchone()
        if existing is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Application not found"
            )

        modifies_release_state = any(
            k in raw_updates and raw_updates[k] != existing[k] for k in release_state_fields
        )
        effective_env = raw_updates.get("environment", existing["environment"])
        if modifies_release_state and effective_env == "production" and not confirmed:
            record_audit_event(
                conn,
                action="application.update",
                resource_type="application",
                resource_id=application_id,
                result="denied",
                actor_id=user.id,
                actor_email=user.email,
                details={"reason": "production_release_state_requires_confirmation"},
                ip_address=client_ip,
            )
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    "Modifying current_version or image_ref directly on a production application "
                    "requires confirmed=true (or use the Releases workflow)."
                ),
            )

        assignments = []
        values: list[object] = []
        for key, val in raw_updates.items():
            if key in allowed_columns:
                assignments.append(f"{key} = ?")
                values.append(val.strip() if isinstance(val, str) else val)

        now = utc_now_iso()
        assignments.append("updated_at = ?")
        values.append(now)
        values.append(application_id)

        # Column names are restricted to allowed_columns; all values are parameterized.
        query = (
            f"UPDATE applications SET {', '.join(assignments)} "  # noqa: S608  # nosec B608
            "WHERE id = ?"
        )
        conn.execute(query, tuple(values))
        row = conn.execute("SELECT * FROM applications WHERE id = ?", (application_id,)).fetchone()
        record_audit_event(
            conn,
            action="application.update",
            resource_type="application",
            resource_id=application_id,
            result="success",
            actor_id=user.id,
            actor_email=user.email,
            details={
                "fields": sorted(raw_updates.keys()),
                "release_state_changed": modifies_release_state,
                "note": change_note,
            },
            ip_address=client_ip,
        )
    return row_to_application(row)


@router.delete("/{application_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_application(
    application_id: int,
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    user: Annotated[UserResponse, Depends(require_operator)],
) -> None:
    client_ip = get_client_ip(request, settings)
    with get_connection(settings.db_path) as conn:
        existing = conn.execute(
            "SELECT name FROM applications WHERE id = ?", (application_id,)
        ).fetchone()
        if existing is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Application not found"
            )
        conn.execute("DELETE FROM applications WHERE id = ?", (application_id,))
        record_audit_event(
            conn,
            action="application.delete",
            resource_type="application",
            resource_id=application_id,
            result="success",
            actor_id=user.id,
            actor_email=user.email,
            details={"name": existing["name"]},
            ip_address=client_ip,
        )
