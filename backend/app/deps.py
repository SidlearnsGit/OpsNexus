"""FastAPI shared dependencies for settings, authentication, and RBAC."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status

from app.config import Settings
from app.db import get_connection
from app.schemas import UserResponse
from app.security import hash_session_token


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def _extract_token(request: Request, cookie_name: str) -> str | None:
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        token = auth_header[7:].strip()
        if token:
            return token
    cookie_token = request.cookies.get(cookie_name)
    if cookie_token:
        return cookie_token.strip()
    return None


def get_optional_user(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
) -> UserResponse | None:
    token = _extract_token(request, settings.session_cookie_name)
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
    user: Annotated[UserResponse | None, Depends(get_optional_user)],
) -> UserResponse:
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
        )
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
