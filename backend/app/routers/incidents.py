"""Incident management and investigation notes routes with validation & audit logging."""

from __future__ import annotations

import sqlite3
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from app.config import Settings
from app.db import get_connection, utc_now_iso
from app.deps import get_client_ip, get_current_user, get_settings, require_operator
from app.schemas import (
    IncidentCreate,
    IncidentNoteCreate,
    IncidentNoteResponse,
    IncidentResponse,
    IncidentSeverity,
    IncidentStatus,
    IncidentUpdate,
    UserResponse,
)
from app.services.audit import record_audit_event

router = APIRouter(prefix="/api/v1/incidents", tags=["incidents"])

INCIDENT_SELECT = """
SELECT i.*, a.name AS application_name, u.full_name AS created_by_name
FROM incidents i
LEFT JOIN applications a ON a.id = i.application_id
LEFT JOIN users u ON u.id = i.created_by
"""

NOTES_SELECT = """
SELECT n.*, u.full_name AS author_name
FROM incident_notes n
LEFT JOIN users u ON u.id = n.author_id
WHERE n.incident_id = ?
ORDER BY n.id ASC
"""

_SORT_MAP = {
    "newest": "i.id DESC",
    "oldest": "i.id ASC",
    "updated_desc": "i.updated_at DESC",
}


def build_incident_response(
    conn: sqlite3.Connection, row: sqlite3.Row, include_notes: bool = True
) -> IncidentResponse:
    notes: list[IncidentNoteResponse] = []
    if include_notes:
        note_rows = conn.execute(NOTES_SELECT, (row["id"],)).fetchall()
        notes = [
            IncidentNoteResponse(
                id=nr["id"],
                incident_id=nr["incident_id"],
                body=nr["body"],
                author_id=nr["author_id"],
                author_name=nr["author_name"],
                created_at=nr["created_at"],
            )
            for nr in note_rows
        ]
    return IncidentResponse(
        id=row["id"],
        title=row["title"],
        severity=row["severity"],
        status=row["status"],
        application_id=row["application_id"],
        application_name=row["application_name"],
        summary=row["summary"],
        resolution=row["resolution"],
        created_by=row["created_by"],
        created_by_name=row["created_by_name"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
        resolved_at=row["resolved_at"],
        notes=notes,
    )


@router.get("", response_model=list[IncidentResponse])
def list_incidents(
    settings: Annotated[Settings, Depends(get_settings)],
    _: Annotated[UserResponse, Depends(get_current_user)],
    status_filter: Annotated[IncidentStatus | None, Query(alias="status")] = None,
    severity: Annotated[IncidentSeverity | None, Query()] = None,
    search: Annotated[str | None, Query(max_length=100)] = None,
    sort: Annotated[Literal["newest", "oldest", "updated_desc"], Query()] = "newest",
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[IncidentResponse]:
    clauses: list[str] = []
    params: list[object] = []
    if status_filter is not None:
        clauses.append("i.status = ?")
        params.append(status_filter)
    if severity is not None:
        clauses.append("i.severity = ?")
        params.append(severity)
    if search and search.strip():
        like = f"%{search.strip()}%"
        clauses.append("(i.title LIKE ? OR i.summary LIKE ? OR a.name LIKE ?)")
        params.extend([like, like, like])

    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    order_by = _SORT_MAP[sort]
    params.extend([limit, offset])

    with get_connection(settings.db_path) as conn:
        query = f"{INCIDENT_SELECT} {where} ORDER BY {order_by} LIMIT ? OFFSET ?"  # noqa: S608
        rows = conn.execute(query, tuple(params)).fetchall()
        return [build_incident_response(conn, r) for r in rows]


@router.get("/{incident_id}", response_model=IncidentResponse)
def get_incident(
    incident_id: int,
    settings: Annotated[Settings, Depends(get_settings)],
    _: Annotated[UserResponse, Depends(get_current_user)],
) -> IncidentResponse:
    with get_connection(settings.db_path) as conn:
        row = conn.execute(
            f"{INCIDENT_SELECT} WHERE i.id = ?",  # noqa: S608
            (incident_id,),
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Incident not found")
        return build_incident_response(conn, row)


@router.post("", response_model=IncidentResponse, status_code=status.HTTP_201_CREATED)
def create_incident(
    payload: IncidentCreate,
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    user: Annotated[UserResponse, Depends(require_operator)],
) -> IncidentResponse:
    now = utc_now_iso()
    client_ip = get_client_ip(request, settings)
    with get_connection(settings.db_path) as conn:
        if payload.application_id is not None:
            app_row = conn.execute(
                "SELECT id FROM applications WHERE id = ?", (payload.application_id,)
            ).fetchone()
            if app_row is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND, detail="Application not found"
                )
        cursor = conn.execute(
            """
            INSERT INTO incidents (
                title, severity, status, application_id, summary,
                resolution, created_by, created_at, updated_at
            )
            VALUES (?, ?, 'open', ?, ?, '', ?, ?, ?)
            """,
            (
                payload.title.strip(),
                payload.severity,
                payload.application_id,
                payload.summary.strip(),
                user.id,
                now,
                now,
            ),
        )
        row = conn.execute(
            f"{INCIDENT_SELECT} WHERE i.id = ?",  # noqa: S608
            (cursor.lastrowid,),
        ).fetchone()
        record_audit_event(
            conn,
            action="incident.create",
            resource_type="incident",
            resource_id=row["id"],
            result="success",
            actor_id=user.id,
            actor_email=user.email,
            details={"severity": payload.severity, "title": payload.title.strip()},
            ip_address=client_ip,
        )
        return build_incident_response(conn, row)


@router.patch("/{incident_id}", response_model=IncidentResponse)
def update_incident(
    incident_id: int,
    payload: IncidentUpdate,
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    user: Annotated[UserResponse, Depends(require_operator)],
) -> IncidentResponse:
    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No fields provided for update.",
        )

    now = utc_now_iso()
    client_ip = get_client_ip(request, settings)
    allowed = {"title", "severity", "status", "application_id", "summary", "resolution"}
    with get_connection(settings.db_path) as conn:
        existing = conn.execute("SELECT * FROM incidents WHERE id = ?", (incident_id,)).fetchone()
        if existing is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Incident not found")

        if updates.get("application_id") is not None:
            app_row = conn.execute(
                "SELECT id FROM applications WHERE id = ?", (updates["application_id"],)
            ).fetchone()
            if app_row is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND, detail="Application not found"
                )

        assignments: list[str] = []
        values: list[object] = []
        for key, val in updates.items():
            if key in allowed:
                assignments.append(f"{key} = ?")
                values.append(val.strip() if isinstance(val, str) else val)

        if updates.get("status") == "resolved" and not existing["resolved_at"]:
            assignments.append("resolved_at = ?")
            values.append(now)
        elif updates.get("status") and updates["status"] != "resolved":
            assignments.append("resolved_at = NULL")

        assignments.append("updated_at = ?")
        values.append(now)
        values.append(incident_id)

        # Column names are restricted to static allowlist; all values are bound with ?.
        query = (
            f"UPDATE incidents SET {', '.join(assignments)} "  # noqa: S608  # nosec B608
            "WHERE id = ?"
        )
        conn.execute(query, tuple(values))
        row = conn.execute(
            f"{INCIDENT_SELECT} WHERE i.id = ?",  # noqa: S608
            (incident_id,),
        ).fetchone()
        record_audit_event(
            conn,
            action="incident.update",
            resource_type="incident",
            resource_id=incident_id,
            result="success",
            actor_id=user.id,
            actor_email=user.email,
            details={"fields": sorted(updates.keys()), "status": updates.get("status")},
            ip_address=client_ip,
        )
        return build_incident_response(conn, row)


@router.post(
    "/{incident_id}/notes",
    response_model=IncidentNoteResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_incident_note(
    incident_id: int,
    payload: IncidentNoteCreate,
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    user: Annotated[UserResponse, Depends(require_operator)],
) -> IncidentNoteResponse:
    now = utc_now_iso()
    client_ip = get_client_ip(request, settings)
    with get_connection(settings.db_path) as conn:
        existing = conn.execute("SELECT id FROM incidents WHERE id = ?", (incident_id,)).fetchone()
        if existing is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Incident not found")
        cursor = conn.execute(
            """
            INSERT INTO incident_notes (incident_id, body, author_id, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (incident_id, payload.body.strip(), user.id, now),
        )
        conn.execute("UPDATE incidents SET updated_at = ? WHERE id = ?", (now, incident_id))
        note_row = conn.execute(
            """
            SELECT n.*, u.full_name AS author_name
            FROM incident_notes n
            LEFT JOIN users u ON u.id = n.author_id
            WHERE n.id = ?
            """,
            (cursor.lastrowid,),
        ).fetchone()
        record_audit_event(
            conn,
            action="incident.note_add",
            resource_type="incident",
            resource_id=incident_id,
            result="success",
            actor_id=user.id,
            actor_email=user.email,
            ip_address=client_ip,
        )
    return IncidentNoteResponse(
        id=note_row["id"],
        incident_id=note_row["incident_id"],
        body=note_row["body"],
        author_id=note_row["author_id"],
        author_name=note_row["author_name"],
        created_at=note_row["created_at"],
    )
