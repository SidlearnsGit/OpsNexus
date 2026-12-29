"""Release tracking and policy-enforced GitOps rollback workflow routes."""

from __future__ import annotations

import hashlib
import sqlite3
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from app.config import Settings
from app.db import get_connection, utc_now_iso
from app.deps import get_client_ip, get_current_user, get_settings, require_operator
from app.schemas import (
    Environment,
    ReleaseCreate,
    ReleaseResponse,
    ReleaseStatus,
    ReleaseStatusUpdate,
    RollbackDecisionRequest,
    RollbackExecutionUpdate,
    RollbackRequestCreate,
    RollbackRequestResponse,
    UserResponse,
)
from app.services.audit import record_audit_event
from app.services.policy import (
    enforce_production_confirmation,
    enforce_separation_of_duties,
    validate_release_transition,
    validate_rollback_target,
)

router = APIRouter(prefix="/api/v1/releases", tags=["releases"])

RELEASE_SELECT = """
SELECT r.*,
       a.name AS application_name,
       u.full_name AS created_by_name,
       au.full_name AS approved_by_name
FROM releases r
JOIN applications a ON a.id = r.application_id
LEFT JOIN users u ON u.id = r.created_by
LEFT JOIN users au ON au.id = r.approved_by
"""

ROLLBACK_SELECT = """
SELECT rb.*,
       a.name AS application_name,
       rel.version AS target_version,
       rel.image_ref AS target_image_ref,
       rel.image_digest AS target_image_digest,
       req_u.full_name AS requested_by_name,
       app_u.full_name AS approved_by_name
FROM rollback_requests rb
JOIN applications a ON a.id = rb.application_id
JOIN releases rel ON rel.id = rb.target_release_id
LEFT JOIN users req_u ON req_u.id = rb.requested_by
LEFT JOIN users app_u ON app_u.id = rb.approved_by
"""

_SORT_MAP = {
    "newest": "r.id DESC",
    "oldest": "r.id ASC",
    "version": "r.version ASC",
}


def row_to_release(row: sqlite3.Row) -> ReleaseResponse:
    return ReleaseResponse(
        id=row["id"],
        application_id=row["application_id"],
        application_name=row["application_name"],
        version=row["version"],
        image_ref=row["image_ref"],
        image_digest=row["image_digest"],
        deployment_revision=row["deployment_revision"],
        environment=row["environment"],
        commit_sha=row["commit_sha"],
        status=row["status"],
        notes=row["notes"],
        created_by=row["created_by"],
        created_by_name=row["created_by_name"],
        approved_by=row["approved_by"],
        approved_by_name=row["approved_by_name"],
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
        target_image_digest=row["target_image_digest"],
        reason=row["reason"],
        status=row["status"],
        execution_status=row["execution_status"],
        external_run_id=row["external_run_id"],
        external_run_url=row["external_run_url"],
        execution_error=row["execution_error"],
        executed_at=row["executed_at"],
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
    application_id: Annotated[int | None, Query(ge=1)] = None,
    environment: Annotated[Environment | None, Query()] = None,
    release_status: Annotated[ReleaseStatus | None, Query(alias="status")] = None,
    search: Annotated[str | None, Query(max_length=100)] = None,
    sort: Annotated[Literal["newest", "oldest", "version"], Query()] = "newest",
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[ReleaseResponse]:
    clauses: list[str] = []
    params: list[object] = []
    if application_id is not None:
        clauses.append("r.application_id = ?")
        params.append(application_id)
    if environment is not None:
        clauses.append("r.environment = ?")
        params.append(environment)
    if release_status is not None:
        clauses.append("r.status = ?")
        params.append(release_status)
    if search and search.strip():
        like = f"%{search.strip()}%"
        clauses.append("(r.version LIKE ? OR r.image_ref LIKE ? OR a.name LIKE ?)")
        params.extend([like, like, like])

    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    order_by = _SORT_MAP[sort]
    params.extend([limit, offset])

    with get_connection(settings.db_path) as conn:
        query = f"{RELEASE_SELECT} {where} ORDER BY {order_by} LIMIT ? OFFSET ?"  # noqa: S608
        rows = conn.execute(query, tuple(params)).fetchall()
    return [row_to_release(r) for r in rows]


@router.post("", response_model=ReleaseResponse, status_code=status.HTTP_201_CREATED)
def create_release(
    payload: ReleaseCreate,
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    user: Annotated[UserResponse, Depends(require_operator)],
) -> ReleaseResponse:
    # Enforce identical production confirmation policy on POST as on PATCH (prevents bypass)
    enforce_production_confirmation(
        environment=payload.environment,
        target_status=payload.status,
        confirmed=payload.confirmed,
        actor_role=user.role,
    )

    now = utc_now_iso()
    client_ip = get_client_ip(request, settings)
    approved_by = (
        user.id
        if payload.environment == "production" and payload.status in {"deployed", "rolled_back"}
        else None
    )
    with get_connection(settings.db_path) as conn:
        app_row = conn.execute(
            "SELECT id, name FROM applications WHERE id = ?", (payload.application_id,)
        ).fetchone()
        if app_row is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Application not found"
            )
        cursor = conn.execute(
            """
            INSERT INTO releases (
                application_id, version, image_ref, image_digest, deployment_revision,
                environment, commit_sha, status, notes, created_by, approved_by, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                payload.application_id,
                payload.version.strip(),
                payload.image_ref,
                payload.image_digest,
                payload.deployment_revision.strip(),
                payload.environment,
                payload.commit_sha,
                payload.status,
                payload.notes.strip(),
                user.id,
                approved_by,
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
        record_audit_event(
            conn,
            action="release.create",
            resource_type="release",
            resource_id=row["id"],
            result="success",
            actor_id=user.id,
            actor_email=user.email,
            details={
                "application": app_row["name"],
                "version": payload.version.strip(),
                "environment": payload.environment,
                "status": payload.status,
            },
            ip_address=client_ip,
        )
    return row_to_release(row)


@router.patch("/{release_id}/status", response_model=ReleaseResponse)
def update_release_status(
    release_id: int,
    payload: ReleaseStatusUpdate,
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    user: Annotated[UserResponse, Depends(require_operator)],
) -> ReleaseResponse:
    now = utc_now_iso()
    client_ip = get_client_ip(request, settings)
    with get_connection(settings.db_path) as conn:
        existing = conn.execute("SELECT * FROM releases WHERE id = ?", (release_id,)).fetchone()
        if existing is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Release not found")

        validate_release_transition(existing["status"], payload.status)
        enforce_production_confirmation(
            environment=existing["environment"],
            target_status=payload.status,
            confirmed=payload.confirmed,
            actor_role=user.role,
        )

        notes = existing["notes"] if payload.notes is None else payload.notes.strip()
        revision = (
            existing["deployment_revision"]
            if payload.deployment_revision is None
            else payload.deployment_revision.strip()
        )
        approved_by = (
            user.id
            if existing["environment"] == "production"
            and payload.status in {"deployed", "rolled_back"}
            else existing["approved_by"]
        )
        conn.execute(
            """
            UPDATE releases
            SET status = ?, notes = ?, deployment_revision = ?, approved_by = ?
            WHERE id = ?
            """,
            (payload.status, notes, revision, approved_by, release_id),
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
        record_audit_event(
            conn,
            action="release.status_update",
            resource_type="release",
            resource_id=release_id,
            result="success",
            actor_id=user.id,
            actor_email=user.email,
            details={
                "from": existing["status"],
                "to": payload.status,
                "environment": existing["environment"],
                "confirmed": payload.confirmed,
            },
            ip_address=client_ip,
        )
    return row_to_release(row)


@router.get("/rollbacks", response_model=list[RollbackRequestResponse])
def list_rollbacks(
    settings: Annotated[Settings, Depends(get_settings)],
    _: Annotated[UserResponse, Depends(get_current_user)],
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> list[RollbackRequestResponse]:
    with get_connection(settings.db_path) as conn:
        query = f"{ROLLBACK_SELECT} ORDER BY rb.id DESC LIMIT ? OFFSET ?"  # noqa: S608
        rows = conn.execute(query, (limit, offset)).fetchall()
    return [_row_to_rollback(r) for r in rows]


@router.post(
    "/rollbacks",
    response_model=RollbackRequestResponse,
    status_code=status.HTTP_201_CREATED,
)
def request_rollback(
    payload: RollbackRequestCreate,
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    user: Annotated[UserResponse, Depends(require_operator)],
) -> RollbackRequestResponse:
    client_ip = get_client_ip(request, settings)
    with get_connection(settings.db_path) as conn:
        app_row = conn.execute(
            "SELECT id, name, environment FROM applications WHERE id = ?",
            (payload.application_id,),
        ).fetchone()
        if app_row is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Application not found."
            )
        rel_row = conn.execute(
            "SELECT * FROM releases WHERE id = ? AND application_id = ?",
            (payload.target_release_id, payload.application_id),
        ).fetchone()
        if rel_row is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Target release not found for this application.",
            )

        validate_rollback_target(
            target_status=rel_row["status"],
            target_environment=rel_row["environment"],
            app_environment=app_row["environment"],
        )

        # Prevent duplicate open rollback requests for the same app & target
        dup = conn.execute(
            """
            SELECT id FROM rollback_requests
            WHERE application_id = ? AND target_release_id = ? AND status = 'pending_approval'
            """,
            (payload.application_id, payload.target_release_id),
        ).fetchone()
        if dup is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"A pending rollback request (#{dup['id']}) already exists for this target.",
            )

        now = utc_now_iso()
        idem_key = hashlib.sha256(
            f"{payload.application_id}:{payload.target_release_id}:{now}".encode()
        ).hexdigest()[:24]
        cursor = conn.execute(
            """
            INSERT INTO rollback_requests (
                application_id, target_release_id, reason, status,
                execution_status, idempotency_key, requested_by, created_at
            )
            VALUES (?, ?, ?, 'pending_approval', 'not_started', ?, ?, ?)
            """,
            (
                payload.application_id,
                payload.target_release_id,
                payload.reason.strip(),
                idem_key,
                user.id,
                now,
            ),
        )
        row = conn.execute(
            f"{ROLLBACK_SELECT} WHERE rb.id = ?",  # noqa: S608
            (cursor.lastrowid,),
        ).fetchone()
        record_audit_event(
            conn,
            action="rollback.request",
            resource_type="rollback_request",
            resource_id=row["id"],
            result="success",
            actor_id=user.id,
            actor_email=user.email,
            details={
                "application": app_row["name"],
                "target_version": rel_row["version"],
                "reason": payload.reason.strip(),
            },
            ip_address=client_ip,
        )
    return _row_to_rollback(row)


@router.post("/rollbacks/{rollback_id}/decision", response_model=RollbackRequestResponse)
def decide_rollback(
    rollback_id: int,
    payload: RollbackDecisionRequest,
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    user: Annotated[UserResponse, Depends(require_operator)],
) -> RollbackRequestResponse:
    if not payload.confirmed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Explicit human confirmation (confirmed=true) is required.",
        )

    now = utc_now_iso()
    client_ip = get_client_ip(request, settings)
    dispatch_result: dict[str, str] | None = None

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
            record_audit_event(
                conn,
                action="rollback.reject",
                resource_type="rollback_request",
                resource_id=rollback_id,
                result="success",
                actor_id=user.id,
                actor_email=user.email,
                details={"note": payload.decision_note.strip()},
                ip_address=client_ip,
            )
        else:
            enforce_separation_of_duties(
                requested_by=rb_row["requested_by"],
                approver_id=user.id,
                required=settings.require_separate_rollback_approver,
            )
            target = conn.execute(
                """
                SELECT rel.*, a.name AS application_name
                FROM releases rel
                JOIN applications a ON a.id = rel.application_id
                WHERE rel.id = ?
                """,
                (rb_row["target_release_id"],),
            ).fetchone()

            # Do NOT claim rollback is 'executed' until verified! Attempt GitOps dispatch.
            if payload.trigger_gitops:
                dispatch_result = request.app.state.github.dispatch_rollback_workflow(
                    rollback_id=rollback_id,
                    application_name=target["application_name"],
                    environment=target["environment"],
                    target_image_ref=target["image_ref"],
                    target_version=target["version"],
                    target_digest=target["image_digest"],
                    idempotency_key=rb_row["idempotency_key"],
                )
            else:
                dispatch_result = {
                    "execution_status": "unconfigured",
                    "external_run_url": "",
                    "error": "Automated GitOps dispatch skipped by approver; execute manually.",
                }

            conn.execute(
                """
                UPDATE rollback_requests
                SET status = 'approved',
                    approved_by = ?,
                    decision_note = ?,
                    decided_at = ?,
                    execution_status = ?,
                    external_run_url = ?,
                    execution_error = ?
                WHERE id = ?
                """,
                (
                    user.id,
                    payload.decision_note.strip(),
                    now,
                    dispatch_result["execution_status"],
                    dispatch_result["external_run_url"],
                    dispatch_result["error"],
                    rollback_id,
                ),
            )
            record_audit_event(
                conn,
                action="rollback.approve",
                resource_type="rollback_request",
                resource_id=rollback_id,
                result="success",
                actor_id=user.id,
                actor_email=user.email,
                details={
                    "target_version": target["version"],
                    "execution_status": dispatch_result["execution_status"],
                    "note": payload.decision_note.strip(),
                },
                ip_address=client_ip,
            )

        row = conn.execute(
            f"{ROLLBACK_SELECT} WHERE rb.id = ?",  # noqa: S608
            (rollback_id,),
        ).fetchone()
    return _row_to_rollback(row)


@router.patch("/rollbacks/{rollback_id}/execution", response_model=RollbackRequestResponse)
def update_rollback_execution(
    rollback_id: int,
    payload: RollbackExecutionUpdate,
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    user: Annotated[UserResponse, Depends(require_operator)],
) -> RollbackRequestResponse:
    """Record verified GitOps/Argo CD rollout result (marks executed only on success)."""
    now = utc_now_iso()
    client_ip = get_client_ip(request, settings)
    with get_connection(settings.db_path) as conn:
        rb_row = conn.execute(
            "SELECT * FROM rollback_requests WHERE id = ?", (rollback_id,)
        ).fetchone()
        if rb_row is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Rollback request not found."
            )
        if rb_row["status"] != "approved":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Cannot record execution for rollback in status '{rb_row['status']}'.",
            )

        next_status = "executed" if payload.execution_status == "succeeded" else "approved"
        executed_at = now if payload.execution_status in {"succeeded", "failed"} else None
        conn.execute(
            """
            UPDATE rollback_requests
            SET status = ?,
                execution_status = ?,
                external_run_id = ?,
                external_run_url = ?,
                execution_error = ?,
                executed_at = ?
            WHERE id = ?
            """,
            (
                next_status,
                payload.execution_status,
                payload.external_run_id.strip(),
                payload.external_run_url,
                payload.execution_error.strip(),
                executed_at,
                rollback_id,
            ),
        )

        if payload.execution_status == "succeeded":
            target = conn.execute(
                "SELECT * FROM releases WHERE id = ?", (rb_row["target_release_id"],)
            ).fetchone()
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
                    application_id, version, image_ref, image_digest, deployment_revision,
                    environment, commit_sha, status, notes, created_by, approved_by, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, 'rolled_back', ?, ?, ?, ?)
                """,
                (
                    target["application_id"],
                    target["version"],
                    target["image_ref"],
                    target["image_digest"],
                    payload.external_run_id.strip(),
                    target["environment"],
                    target["commit_sha"],
                    f"Rollback #{rollback_id} verified: {rb_row['decision_note']}",
                    rb_row["requested_by"],
                    rb_row["approved_by"],
                    now,
                ),
            )

        row = conn.execute(
            f"{ROLLBACK_SELECT} WHERE rb.id = ?",  # noqa: S608
            (rollback_id,),
        ).fetchone()
        record_audit_event(
            conn,
            action="rollback.execution_update",
            resource_type="rollback_request",
            resource_id=rollback_id,
            result="success" if payload.execution_status != "failed" else "failure",
            actor_id=user.id,
            actor_email=user.email,
            details={
                "execution_status": payload.execution_status,
                "external_run_id": payload.external_run_id.strip(),
            },
            ip_address=client_ip,
        )
    return _row_to_rollback(row)
