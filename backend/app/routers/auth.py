"""Authentication, atomic initial setup, RBAC user management, and CSRF-safe sessions."""

from __future__ import annotations

import secrets
import sqlite3
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status

from app.config import Settings
from app.db import get_connection, get_immediate_connection, utc_now_iso
from app.deps import (
    get_client_ip,
    get_current_user,
    get_optional_user,
    get_settings,
    require_admin,
)
from app.schemas import (
    AuthStatusResponse,
    ChangePasswordRequest,
    CreateUserRequest,
    LoginRequest,
    LoginResponse,
    SetupRequest,
    UpdateUserRequest,
    UserResponse,
)
from app.security import (
    generate_session_token,
    hash_password,
    hash_session_token,
    verify_password,
)
from app.services.audit import record_audit_event

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


def _row_to_user(row: sqlite3.Row) -> UserResponse:
    return UserResponse(
        id=row["id"],
        email=row["email"],
        full_name=row["full_name"],
        role=row["role"],
        is_active=bool(row["is_active"]),
        created_at=row["created_at"],
    )


def _create_session(conn: sqlite3.Connection, user_id: int, ttl_hours: int) -> tuple[str, str]:
    token = generate_session_token()
    now = datetime.now(UTC)
    expires_at = (now + timedelta(hours=ttl_hours)).isoformat()
    conn.execute("DELETE FROM sessions WHERE expires_at <= ?", (now.isoformat(),))
    conn.execute(
        """
        INSERT INTO sessions (user_id, token_hash, created_at, expires_at)
        VALUES (?, ?, ?, ?)
        """,
        (user_id, hash_session_token(token), now.isoformat(), expires_at),
    )
    return token, expires_at


def _set_auth_cookies(
    response: Response, settings: Settings, token: str, csrf_token: str
) -> None:
    max_age = settings.session_ttl_hours * 3600
    response.set_cookie(
        key=settings.session_cookie_name,
        value=token,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
        max_age=max_age,
        path="/",
    )
    # Readable by same-origin frontend JS to echo in X-CSRF-Token header
    response.set_cookie(
        key=settings.csrf_cookie_name,
        value=csrf_token,
        httponly=False,
        samesite="lax",
        secure=settings.cookie_secure,
        max_age=max_age,
        path="/",
    )


def _check_rate_limit(request: Request, limiter_name: str, key: str) -> None:
    limiter = getattr(request.app.state, limiter_name, None)
    if limiter is None:
        return
    allowed, retry_after = limiter.allow(key)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many attempts. Please wait before trying again.",
            headers={"Retry-After": str(retry_after)},
        )


@router.get("/status", response_model=AuthStatusResponse)
def auth_status(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    user: Annotated[UserResponse | None, Depends(get_optional_user)],
) -> AuthStatusResponse:
    with get_connection(settings.db_path) as conn:
        count_row = conn.execute("SELECT COUNT(*) AS cnt FROM users").fetchone()
        user_count = count_row["cnt"] if count_row else 0
    csrf_token = request.cookies.get(settings.csrf_cookie_name) if user else None
    return AuthStatusResponse(
        setup_required=(user_count == 0 and settings.allow_initial_setup),
        authenticated=user is not None,
        user=user,
        csrf_token=csrf_token,
    )


@router.post("/setup", response_model=LoginResponse, status_code=status.HTTP_201_CREATED)
def initial_setup(
    payload: SetupRequest,
    request: Request,
    response: Response,
    settings: Annotated[Settings, Depends(get_settings)],
) -> LoginResponse:
    client_ip = get_client_ip(request, settings)
    _check_rate_limit(request, "setup_limiter", f"setup:{client_ip}")

    if not settings.allow_initial_setup:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Initial setup endpoint is disabled.",
        )

    # Acquire SQLite write lock immediately to prevent concurrent multi-admin setup race
    with get_immediate_connection(settings.db_path) as conn:
        count_row = conn.execute("SELECT COUNT(*) AS cnt FROM users").fetchone()
        if count_row and count_row["cnt"] > 0:
            record_audit_event(
                conn,
                action="auth.setup",
                resource_type="user",
                result="denied",
                actor_email=payload.email,
                details={"reason": "already_initialized"},
                ip_address=client_ip,
            )
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Initial setup has already been completed.",
            )
        cursor = conn.execute(
            """
            INSERT INTO users (email, full_name, password_hash, role, is_active, created_at)
            VALUES (?, ?, ?, 'admin', 1, ?)
            """,
            (
                payload.email,
                payload.full_name.strip(),
                hash_password(payload.password),
                utc_now_iso(),
            ),
        )
        user_row = conn.execute("SELECT * FROM users WHERE id = ?", (cursor.lastrowid,)).fetchone()
        token, expires_at = _create_session(conn, user_row["id"], settings.session_ttl_hours)
        record_audit_event(
            conn,
            action="auth.setup",
            resource_type="user",
            resource_id=user_row["id"],
            result="success",
            actor_id=user_row["id"],
            actor_email=user_row["email"],
            details={"role": "admin"},
            ip_address=client_ip,
        )

    csrf_token = secrets.token_urlsafe(24)
    _set_auth_cookies(response, settings, token, csrf_token)
    return LoginResponse(user=_row_to_user(user_row), expires_at=expires_at, csrf_token=csrf_token)


@router.post("/login", response_model=LoginResponse)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    settings: Annotated[Settings, Depends(get_settings)],
) -> LoginResponse:
    client_ip = get_client_ip(request, settings)
    _check_rate_limit(request, "login_limiter", f"login:{client_ip}:{payload.email}")

    with get_connection(settings.db_path) as conn:
        user_row = conn.execute(
            "SELECT * FROM users WHERE email = ?",
            (payload.email,),
        ).fetchone()
        invalid = (
            user_row is None
            or not user_row["is_active"]
            or not verify_password(payload.password, user_row["password_hash"])
        )
        if invalid:
            record_audit_event(
                conn,
                action="auth.login",
                resource_type="session",
                result="failure",
                actor_id=user_row["id"] if user_row is not None else None,
                actor_email=payload.email,
                details={"reason": "invalid_credentials_or_inactive"},
                ip_address=client_ip,
            )
        else:
            token, expires_at = _create_session(conn, user_row["id"], settings.session_ttl_hours)
            record_audit_event(
                conn,
                action="auth.login",
                resource_type="session",
                resource_id=user_row["id"],
                result="success",
                actor_id=user_row["id"],
                actor_email=user_row["email"],
                ip_address=client_ip,
            )

    if invalid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    csrf_token = secrets.token_urlsafe(24)
    _set_auth_cookies(response, settings, token, csrf_token)
    return LoginResponse(user=_row_to_user(user_row), expires_at=expires_at, csrf_token=csrf_token)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    request: Request,
    response: Response,
    settings: Annotated[Settings, Depends(get_settings)],
) -> None:
    token = request.cookies.get(settings.session_cookie_name)
    auth_header = request.headers.get("Authorization", "")
    if not token and auth_header.startswith("Bearer "):
        token = auth_header[7:].strip()

    if token:
        with get_connection(settings.db_path) as conn:
            conn.execute("DELETE FROM sessions WHERE token_hash = ?", (hash_session_token(token),))
            record_audit_event(
                conn,
                action="auth.logout",
                resource_type="session",
                result="success",
                ip_address=get_client_ip(request, settings),
            )

    response.delete_cookie(key=settings.session_cookie_name, path="/")
    response.delete_cookie(key=settings.csrf_cookie_name, path="/")


@router.get("/me", response_model=UserResponse)
def get_me(user: Annotated[UserResponse, Depends(get_current_user)]) -> UserResponse:
    return user


@router.post("/change-password", status_code=status.HTTP_204_NO_CONTENT)
def change_password(
    payload: ChangePasswordRequest,
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    user: Annotated[UserResponse, Depends(get_current_user)],
) -> None:
    client_ip = get_client_ip(request, settings)
    with get_connection(settings.db_path) as conn:
        user_row = conn.execute("SELECT * FROM users WHERE id = ?", (user.id,)).fetchone()
        if user_row is None or not verify_password(
            payload.current_password, user_row["password_hash"]
        ):
            record_audit_event(
                conn,
                action="auth.change_password",
                resource_type="user",
                resource_id=user.id,
                result="failure",
                actor_id=user.id,
                actor_email=user.email,
                ip_address=client_ip,
            )
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Current password is incorrect.",
            )
        conn.execute(
            "UPDATE users SET password_hash = ? WHERE id = ?",
            (hash_password(payload.new_password), user.id),
        )
        # Revoke all other sessions for security (keep current session token alive if provided)
        current_token = request.cookies.get(settings.session_cookie_name)
        auth_header = request.headers.get("Authorization", "")
        if not current_token and auth_header.startswith("Bearer "):
            current_token = auth_header[7:].strip()
        if current_token:
            conn.execute(
                "DELETE FROM sessions WHERE user_id = ? AND token_hash != ?",
                (user.id, hash_session_token(current_token)),
            )
        record_audit_event(
            conn,
            action="auth.change_password",
            resource_type="user",
            resource_id=user.id,
            result="success",
            actor_id=user.id,
            actor_email=user.email,
            ip_address=client_ip,
        )


@router.post("/users", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: CreateUserRequest,
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    admin: Annotated[UserResponse, Depends(require_admin)],
) -> UserResponse:
    client_ip = get_client_ip(request, settings)
    with get_connection(settings.db_path) as conn:
        try:
            cursor = conn.execute(
                """
                INSERT INTO users (email, full_name, password_hash, role, is_active, created_at)
                VALUES (?, ?, ?, ?, 1, ?)
                """,
                (
                    payload.email,
                    payload.full_name.strip(),
                    hash_password(payload.password),
                    payload.role,
                    utc_now_iso(),
                ),
            )
        except sqlite3.IntegrityError as exc:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A user with this email already exists.",
            ) from exc
        row = conn.execute("SELECT * FROM users WHERE id = ?", (cursor.lastrowid,)).fetchone()
        record_audit_event(
            conn,
            action="user.create",
            resource_type="user",
            resource_id=row["id"],
            result="success",
            actor_id=admin.id,
            actor_email=admin.email,
            details={"created_email": row["email"], "role": row["role"]},
            ip_address=client_ip,
        )
    return _row_to_user(row)


@router.patch("/users/{user_id}", response_model=UserResponse)
def update_user(
    user_id: int,
    payload: UpdateUserRequest,
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    admin: Annotated[UserResponse, Depends(require_admin)],
) -> UserResponse:
    updates = payload.model_dump(exclude_unset=True, exclude_none=True)
    if not updates:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No fields provided for update.",
        )
    if user_id == admin.id and updates.get("is_active") is False:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Admins cannot deactivate their own account.",
        )
    if user_id == admin.id and updates.get("role") and updates["role"] != "admin":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Admins cannot remove their own admin role.",
        )

    client_ip = get_client_ip(request, settings)
    with get_connection(settings.db_path) as conn:
        existing = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if existing is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

        assignments: list[str] = []
        values: list[object] = []
        if "full_name" in updates:
            assignments.append("full_name = ?")
            values.append(str(updates["full_name"]).strip())
        if "role" in updates:
            assignments.append("role = ?")
            values.append(updates["role"])
        if "is_active" in updates:
            assignments.append("is_active = ?")
            values.append(1 if updates["is_active"] else 0)
        values.append(user_id)

        # Column assignments are hardcoded literals; all values are bound with ?.
        query = (
            f"UPDATE users SET {', '.join(assignments)} "  # noqa: S608  # nosec B608
            "WHERE id = ?"
        )
        conn.execute(query, tuple(values))
        if updates.get("is_active") is False:
            conn.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        record_audit_event(
            conn,
            action="user.update",
            resource_type="user",
            resource_id=user_id,
            result="success",
            actor_id=admin.id,
            actor_email=admin.email,
            details=updates,
            ip_address=client_ip,
        )
    return _row_to_user(row)


@router.get("/users", response_model=list[UserResponse])
def list_users(
    settings: Annotated[Settings, Depends(get_settings)],
    _: Annotated[UserResponse, Depends(require_admin)],
) -> list[UserResponse]:
    with get_connection(settings.db_path) as conn:
        rows = conn.execute("SELECT * FROM users ORDER BY id ASC").fetchall()
    return [_row_to_user(r) for r in rows]
