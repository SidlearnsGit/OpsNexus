"""FastAPI shared dependencies: settings, trusted proxy IP, CSRF, auth & RBAC."""

from __future__ import annotations

import hmac
from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status

from app.config import Settings
from app.db import get_connection
from app.schemas import UserResponse
from app.security import hash_session_token


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_client_ip(request: Request, settings: Settings) -> str:
    """Only trust X-Forwarded-For when direct peer IP is in OPSNEXUS_TRUSTED_PROXIES."""
    peer_ip = request.client.host if request.client else ""
    if peer_ip in settings.trusted_proxies:
        forwarded = request.headers.get("X-Forwarded-For", "").split(",")[0].strip()
        if forwarded:
            return forwarded
    return peer_ip


def _extract_token(request: Request, cookie_name: str) -> tuple[str | None, str]:
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        token = auth_header[7:].strip()
        if token:
            return token, "bearer"
    cookie_token = request.cookies.get(cookie_name)
    if cookie_token:
        return cookie_token.strip(), "cookie"
    return None, "none"


def verify_csrf(request: Request, settings: Settings) -> None:
    """Verify double-submit CSRF token and Origin header for cookie-authenticated mutations."""
    if not settings.csrf_enabled:
        return
    if request.method in {"GET", "HEAD", "OPTIONS"}:
        return

    token, auth_via = _extract_token(request, settings.session_cookie_name)
    if not token or auth_via != "cookie":
        return

    origin = request.headers.get("Origin", "").strip()
    if origin and origin not in settings.cors_origins:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cross-origin request rejected.",
        )

    cookie_csrf = request.cookies.get(settings.csrf_cookie_name, "")
    header_csrf = request.headers.get("X-CSRF-Token", "")
    if not cookie_csrf or not header_csrf or not hmac.compare_digest(cookie_csrf, header_csrf):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Missing or invalid CSRF token.",
        )


def get_optional_user(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
) -> UserResponse | None:
    token, _ = _extract_token(request, settings.session_cookie_name)
    if not token:
        return None
    token_hash = hash_session_token(token)
    now_iso = datetime.now(UTC).isoformat()

    with get_connection(settings.db_path) as conn:
        row = conn.execute(
            """
            SELECT u.id, u.email, u.full_name, u.role, u.is_active, u.created_at, s.expires_at
            FROM sessions s
            JOIN users u ON u.id = s.user_id
            WHERE s.token_hash = ?
            """,
            (token_hash,),
        ).fetchone()
        if row is None:
            return None
        if row["expires_at"] <= now_iso or not row["is_active"]:
            conn.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash,))
            return None
        return UserResponse(
            id=row["id"],
            email=row["email"],
            full_name=row["full_name"],
            role=row["role"],
            is_active=bool(row["is_active"]),
            created_at=row["created_at"],
        )


def get_current_user(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    user: Annotated[UserResponse | None, Depends(get_optional_user)],
) -> UserResponse:
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
        )
    verify_csrf(request, settings)
    return user


def require_operator(
    user: Annotated[UserResponse, Depends(get_current_user)],
) -> UserResponse:
    if user.role not in {"admin", "operator"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Operator or admin role required",
        )
    return user


def require_admin(
    user: Annotated[UserResponse, Depends(get_current_user)],
) -> UserResponse:
    if user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin role required",
        )
    return user


def verify_metrics_access(request: Request, settings: Settings) -> None:
    """Protect /metrics: allow configured bearer token, admin session, or explicit public opt-in."""
    if settings.metrics_allow_public:
        return
    if settings.metrics_token:
        auth_header = request.headers.get("Authorization", "")
        if auth_header.startswith("Bearer "):
            candidate = auth_header[7:].strip()
            if candidate and hmac.compare_digest(candidate, settings.metrics_token):
                return
    # Allow authenticated admin/operator session to view /metrics inside private network
    user = get_optional_user(request, settings)
    if user is not None and user.role in {"admin", "operator"}:
        return
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Metrics endpoint requires OPSNEXUS_METRICS_TOKEN or operator/admin session.",
    )
