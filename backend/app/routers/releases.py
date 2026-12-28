"""Release tracking and human-approved rollback workflow routes."""

from __future__ import annotations

import sqlite3
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.config import Settings
from app.db import get_connection, utc_now_iso
from app.deps import get_current_user, get_settings, require_operator
from app.schemas import (
    ReleaseCreate,
    ReleaseResponse,
    ReleaseStatusUpdate,
    RollbackDecisionRequest,
    RollbackRequestCreate,
    RollbackRequestResponse,
    UserResponse,
)

router = APIRouter(prefix="/api/v1/releases", tags=["releases"])

RELEASE_SELECT = """
SELECT r.*, a.name AS application_name, u.full_name AS created_by_name
FROM releases r
JOIN applications a ON a.id = r.application_id
LEFT JOIN users u ON u.id = r.created_by
"""

ROLLBACK_SELECT = """
SELECT rb.*,
       a.name AS application_name,
       rel.version AS target_version,
       rel.image_ref AS target_image_ref,
       req_u.full_name AS requested_by_name,
       app_u.full_name AS approved_by_name
FROM rollback_requests rb
JOIN applications a ON a.id = rb.application_id
JOIN releases rel ON rel.id = rb.target_release_id
LEFT JOIN users req_u ON req_u.id = rb.requested_by
LEFT JOIN users app_u ON app_u.id = rb.approved_by
"""


def row_to_release(row: sqlite3.Row) -> ReleaseResponse:
    return ReleaseResponse(
        id=row["id"],
        application_id=row["application_id"],
        application_name=row["application_name"],
        version=row["version"],
        image_ref=row["image_ref"],
        environment=row["environment"],
        commit_sha=row["commit_sha"],
        status=row["status"],
        notes=row["notes"],
        created_by=row["created_by"],
        created_by_name=row["created_by_name"],
        created_at=row["created_at"],
    )


def _row_to_rollback(row: sqlite3.Row) -> RollbackRequestResponse:
    return RollbackRequestResponse(
        id=row["id"],
        application_id=row["application_id"],
        application_name=row["application_name"],
        target_release_id=row["target_release_id"],
        target_version=row["target_version"],
        target_image_ref=row["target_image_ref"],
        reason=row["reason"],
        status=row["status"],
        requested_by=row["requested_by"],
        requested_by_name=row["requested_by_name"],
        approved_by=row["approved_by"],
        approved_by_name=row["approved_by_name"],
        decision_note=row["decision_note"],
        created_at=row["created_at"],
        decided_at=row["decided_at"],
    )


@router.get("", response_model=list[ReleaseResponse])
def list_releases(
    settings: Annotated[Settings, Depends(get_settings)],
    _: Annotated[UserResponse, Depends(get_current_user)],
    application_id: int | None = Query(default=None, ge=1),
) -> list[ReleaseResponse]:
    with get_connection(settings.db_path) as conn:
        if application_id is not None:
            rows = conn.execute(
                f"{RELEASE_SELECT} WHERE r.application_id = ? ORDER BY r.id DESC",  # noqa: S608
                (application_id,),
            ).fetchall()
        else:
            rows = conn.execute(f"{RELEASE_SELECT} ORDER BY r.id DESC").fetchall()  # noqa: S608
    return [row_to_release(r) for r in rows]


@router.post("", response_model=ReleaseResponse, status_code=status.HTTP_201_CREATED)
def create_release(
    payload: ReleaseCreate,
    settings: Annotated[Settings, Depends(get_settings)],
    user: Annotated[UserResponse, Depends(require_operator)],
) -> ReleaseResponse:
    now = utc_now_iso()
    with get_connection(settings.db_path) as conn:
        app_row = conn.execute(
            "SELECT id FROM applications WHERE id = ?", (payload.application_id,)
        ).fetchone()
        if app_row is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Application not found"
            )
        cursor = conn.execute(
            """
            INSERT INTO releases (
                application_id, version, image_ref, environment,
                commit_sha, status, notes, created_by, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                payload.application_id,
                payload.version.strip(),
                payload.image_ref,
                payload.environment,
                payload.commit_sha,
                payload.status,
                payload.notes.strip(),
                user.id,
                now,
            ),
        )
        if payload.status == "deployed":
            conn.execute(
                """
                UPDATE applications
                SET current_version = ?, image_ref = ?, deployment_status = 'healthy',
                    updated_at = ?
                WHERE id = ?
                """,
                (payload.version.strip(), payload.image_ref, now, payload.application_id),
            )
        row = conn.execute(
            f"{RELEASE_SELECT} WHERE r.id = ?",  # noqa: S608
            (cursor.lastrowid,),
        ).fetchone()
    return row_to_release(row)


@router.patch("/{release_id}/status", response_model=ReleaseResponse)
def update_release_status(
    release_id: int,
    payload: ReleaseStatusUpdate,
    settings: Annotated[Settings, Depends(get_settings)],
    _: Annotated[UserResponse, Depends(require_operator)],
) -> ReleaseResponse:
    now = utc_now_iso()
    with get_connection(settings.db_path) as conn:
        existing = conn.execute("SELECT * FROM releases WHERE id = ?", (release_id,)).fetchone()
        if existing is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Release not found")
        if (
            existing["environment"] == "production"
            and payload.status in {"deployed", "rolled_back"}
            and not payload.confirmed
        ):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Explicit confirmation (confirmed=true) required for production changes.",
            )

        notes = existing["notes"] if payload.notes is None else payload.notes.strip()
        conn.execute(
            "UPDATE releases SET status = ?, notes = ? WHERE id = ?",
            (payload.status, notes, release_id),
        )

        app_status_map = {
            "rolling_out": "deploying",
            "deployed": "healthy",
            "failed": "failed",
            "rolled_back": "healthy",
        }
        if payload.status in app_status_map:
            if payload.status == "deployed":
                conn.execute(
                    """
                    UPDATE applications
                    SET current_version = ?, image_ref = ?, deployment_status = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        existing["version"],
                        existing["image_ref"],
                        app_status_map[payload.status],
                        now,
                        existing["application_id"],
                    ),
                )
            else:
                conn.execute(
                    "UPDATE applications SET deployment_status = ?, updated_at = ? WHERE id = ?",
                    (app_status_map[payload.status], now, existing["application_id"]),
                )

        row = conn.execute(
            f"{RELEASE_SELECT} WHERE r.id = ?",  # noqa: S608
            (release_id,),
        ).fetchone()
    return row_to_release(row)


@router.get("/rollbacks", response_model=list[RollbackRequestResponse])
def list_rollbacks(
    settings: Annotated[Settings, Depends(get_settings)],
    _: Annotated[UserResponse, Depends(get_current_user)],
) -> list[RollbackRequestResponse]:
    with get_connection(settings.db_path) as conn:
        rows = conn.execute(f"{ROLLBACK_SELECT} ORDER BY rb.id DESC").fetchall()  # noqa: S608
    return [_row_to_rollback(r) for r in rows]


@router.post(
    "/rollbacks",
    response_model=RollbackRequestResponse,
    status_code=status.HTTP_201_CREATED,
)
def request_rollback(
    payload: RollbackRequestCreate,
    settings: Annotated[Settings, Depends(get_settings)],
    user: Annotated[UserResponse, Depends(require_operator)],
) -> RollbackRequestResponse:
    with get_connection(settings.db_path) as conn:
        rel_row = conn.execute(
            "SELECT * FROM releases WHERE id = ? AND application_id = ?",
            (payload.target_release_id, payload.application_id),
        ).fetchone()
        if rel_row is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Target release not found for this application.",
            )
        cursor = conn.execute(
            """
            INSERT INTO rollback_requests (
                application_id, target_release_id, reason, status,
                requested_by, created_at
            )
            VALUES (?, ?, ?, 'pending_approval', ?, ?)
            """,
            (
                payload.application_id,
                payload.target_release_id,
                payload.reason.strip(),
                user.id,
                utc_now_iso(),
            ),
        )
        row = conn.execute(
            f"{ROLLBACK_SELECT} WHERE rb.id = ?",  # noqa: S608
            (cursor.lastrowid,),
        ).fetchone()
    return _row_to_rollback(row)


@router.post("/rollbacks/{rollback_id}/decision", response_model=RollbackRequestResponse)
def decide_rollback(
    rollback_id: int,
    payload: RollbackDecisionRequest,
    settings: Annotated[Settings, Depends(get_settings)],
    user: Annotated[UserResponse, Depends(require_operator)],
) -> RollbackRequestResponse:
    if not payload.confirmed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Explicit human confirmation (confirmed=true) is required.",
        )

    now = utc_now_iso()
    with get_connection(settings.db_path) as conn:
        rb_row = conn.execute(
            "SELECT * FROM rollback_requests WHERE id = ?",
            (rollback_id,),
        ).fetchone()
        if rb_row is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Rollback request not found.",
            )
        if rb_row["status"] != "pending_approval":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Rollback request is already {rb_row['status']}.",
            )

        if payload.decision == "reject":
            conn.execute(
                """
                UPDATE rollback_requests
                SET status = 'rejected', approved_by = ?, decision_note = ?, decided_at = ?
                WHERE id = ?
                """,
                (user.id, payload.decision_note.strip(), now, rollback_id),
            )
        else:
            target = conn.execute(
                "SELECT * FROM releases WHERE id = ?", (rb_row["target_release_id"],)
            ).fetchone()
            conn.execute(
                """
                UPDATE rollback_requests
                SET status = 'executed', approved_by = ?, decision_note = ?, decided_at = ?
                WHERE id = ?
                """,
                (user.id, payload.decision_note.strip(), now, rollback_id),
            )
            conn.execute(
                """
                UPDATE applications
                SET current_version = ?, image_ref = ?, deployment_status = 'healthy',
                    updated_at = ?
                WHERE id = ?
                """,
                (target["version"], target["image_ref"], now, rb_row["application_id"]),
            )
            conn.execute(
                """
                INSERT INTO releases (
                    application_id, version, image_ref, environment,
                    commit_sha, status, notes, created_by, created_at
                )
                VALUES (?, ?, ?, ?, ?, 'rolled_back', ?, ?, ?)
                """,
                (
                    target["application_id"],
                    target["version"],
                    target["image_ref"],
                    target["environment"],
                    target["commit_sha"],
                    f"Rollback #{rollback_id} approved: {payload.decision_note.strip()}",
                    user.id,
                    now,
                ),
            )

        row = conn.execute(
            f"{ROLLBACK_SELECT} WHERE rb.id = ?",  # noqa: S608
            (rollback_id,),
        ).fetchone()
    return _row_to_rollback(row)
