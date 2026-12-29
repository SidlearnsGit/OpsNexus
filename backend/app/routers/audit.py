"""Read-only paginated audit log routes."""

from __future__ import annotations

import json
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.config import Settings
from app.db import get_connection
from app.deps import get_settings, require_operator
from app.schemas import AuditLogResponse, AuditResult, UserResponse

router = APIRouter(prefix="/api/v1/audit", tags=["audit"])


@router.get("", response_model=list[AuditLogResponse])
def list_audit_logs(
    settings: Annotated[Settings, Depends(get_settings)],
    _: Annotated[UserResponse, Depends(require_operator)],
    action: Annotated[str | None, Query(max_length=80)] = None,
    resource_type: Annotated[str | None, Query(max_length=64)] = None,
    result: Annotated[AuditResult | None, Query()] = None,
    search: Annotated[str | None, Query(max_length=100)] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[AuditLogResponse]:
    clauses: list[str] = []
    params: list[object] = []
    if action and action.strip():
        clauses.append("action LIKE ?")
        params.append(f"%{action.strip()}%")
    if resource_type and resource_type.strip():
        clauses.append("resource_type = ?")
        params.append(resource_type.strip())
    if result is not None:
        clauses.append("result = ?")
        params.append(result)
    if search and search.strip():
        like = f"%{search.strip()}%"
        clauses.append("(actor_email LIKE ? OR details LIKE ? OR request_id LIKE ?)")
        params.extend([like, like, like])

    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    params.extend([limit, offset])

    with get_connection(settings.db_path) as conn:
        # WHERE clauses are static literals; all values are bound with ?.
        query = (
            f"SELECT * FROM audit_logs {where} "  # noqa: S608  # nosec B608
            "ORDER BY id DESC LIMIT ? OFFSET ?"
        )
        rows = conn.execute(query, tuple(params)).fetchall()

    items: list[AuditLogResponse] = []
    for row in rows:
        try:
            details = json.loads(row["details"]) if row["details"] else {}
        except ValueError:
            details = {"raw": str(row["details"])}
        items.append(
            AuditLogResponse(
                id=row["id"],
                actor_id=row["actor_id"],
                actor_email=row["actor_email"],
                action=row["action"],
                resource_type=row["resource_type"],
                resource_id=row["resource_id"],
                result=row["result"],
                details=details if isinstance(details, dict) else {"value": details},
                request_id=row["request_id"],
                ip_address=row["ip_address"],
                created_at=row["created_at"],
            )
        )
    return items
