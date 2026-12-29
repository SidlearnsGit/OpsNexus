"""Structured audit logging persisted in SQLite and emitted as JSON logs."""

from __future__ import annotations

import json
import logging
import sqlite3
from typing import Any

from app.db import utc_now_iso
from app.logging_utils import log_event, request_id_var

logger = logging.getLogger("opsnexus.audit")

_BLOCKED_DETAIL_KEYS = {"password", "passwd", "token", "secret", "authorization", "cookie"}


def _sanitize_details(details: dict[str, Any] | None) -> dict[str, Any]:
    if not details:
        return {}
    cleaned: dict[str, Any] = {}
    for key, val in details.items():
        if any(b in key.lower() for b in _BLOCKED_DETAIL_KEYS):
            cleaned[key] = "[REDACTED]"
        else:
            cleaned[key] = val
    return cleaned


def record_audit_event(
    conn: sqlite3.Connection,
    *,
    action: str,
    resource_type: str,
    result: str,
    actor_id: int | None = None,
    actor_email: str = "system",
    resource_id: str | int = "",
    details: dict[str, Any] | None = None,
    ip_address: str = "",
) -> None:
    """Persist an audit log entry using the caller's active SQLite transaction."""
    safe_details = _sanitize_details(details)
    req_id = request_id_var.get()
    now = utc_now_iso()
    conn.execute(
        """
        INSERT INTO audit_logs (
            actor_id, actor_email, action, resource_type, resource_id,
            result, details, request_id, ip_address, created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            actor_id,
            actor_email,
            action,
            resource_type,
            str(resource_id),
            result,
            json.dumps(safe_details, default=str),
            req_id,
            ip_address,
            now,
        ),
    )
    level = logging.INFO if result == "success" else logging.WARNING
    log_event(
        logger,
        level,
        "audit_event",
        action=action,
        resource_type=resource_type,
        resource_id=str(resource_id),
        result=result,
        actor_email=actor_email,
        details=safe_details,
        ip_address=ip_address,
    )
