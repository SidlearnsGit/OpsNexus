"""Incident management and investigation notes routes."""

from __future__ import annotations

import sqlite3
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.config import Settings
from app.db import get_connection, utc_now_iso
from app.deps import get_current_user, get_settings, require_operator
from app.schemas import (
    IncidentCreate,
    IncidentNoteCreate,
    IncidentNoteResponse,
    IncidentResponse,
    IncidentUpdate,
    UserResponse,
)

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
    status_filter: str | None = Query(default=None, alias="status"),
) -> list[IncidentResponse]:
    with get_connection(settings.db_path) as conn:
        if status_filter:
            rows = conn.execute(
                f"{INCIDENT_SELECT} WHERE i.status = ? ORDER BY i.id DESC",  # noqa: S608
                (status_filter,),
            ).fetchall()
        else:
            rows = conn.execute(f"{INCIDENT_SELECT} ORDER BY i.id DESC").fetchall()  # noqa: S608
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
    settings: Annotated[Settings, Depends(get_settings)],
    user: Annotated[UserResponse, Depends(require_operator)],
) -> IncidentResponse:
    now = utc_now_iso()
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
        return build_incident_response(conn, row)


@router.patch("/{incident_id}", response_model=IncidentResponse)
def update_incident(
    incident_id: int,
    payload: IncidentUpdate,
    settings: Annotated[Settings, Depends(get_settings)],
    _: Annotated[UserResponse, Depends(require_operator)],
) -> IncidentResponse:
    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No fields provided for update.",
        )

    now = utc_now_iso()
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

        query = f"UPDATE incidents SET {', '.join(assignments)} WHERE id = ?"  # noqa: S608
        conn.execute(query, tuple(values))
        row = conn.execute(
            f"{INCIDENT_SELECT} WHERE i.id = ?",  # noqa: S608
            (incident_id,),
        ).fetchone()
        return build_incident_response(conn, row)


@router.post(
    "/{incident_id}/notes",
    response_model=IncidentNoteResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_incident_note(
    incident_id: int,
    payload: IncidentNoteCreate,
    settings: Annotated[Settings, Depends(get_settings)],
    user: Annotated[UserResponse, Depends(require_operator)],
) -> IncidentNoteResponse:
    now = utc_now_iso()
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
    return IncidentNoteResponse(
        id=note_row["id"],
        incident_id=note_row["incident_id"],
        body=note_row["body"],
        author_id=note_row["author_id"],
        author_name=note_row["author_name"],
        created_at=note_row["created_at"],
    )
