"""Authentication, initial setup, and session management routes."""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status

from app.config import Settings
from app.db import get_connection, utc_now_iso
from app.deps import get_current_user, get_optional_user, get_settings, require_admin
from app.schemas import (
    AuthStatusResponse,
    CreateUserRequest,
    LoginRequest,
    LoginResponse,
    SetupRequest,
    UserResponse,
)
from app.security import (
    generate_session_token,
    hash_password,
    hash_session_token,
    verify_password,
)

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


def _set_session_cookie(response: Response, settings: Settings, token: str) -> None:
    response.set_cookie(
        key=settings.session_cookie_name,
        value=token,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
        max_age=settings.session_ttl_hours * 3600,
        path="/",
    )


@router.get("/status", response_model=AuthStatusResponse)
def auth_status(
    settings: Annotated[Settings, Depends(get_settings)],
    user: Annotated[UserResponse | None, Depends(get_optional_user)],
) -> AuthStatusResponse:
    with get_connection(settings.db_path) as conn:
        count_row = conn.execute("SELECT COUNT(*) AS cnt FROM users").fetchone()
        user_count = count_row["cnt"] if count_row else 0
    return AuthStatusResponse(
        setup_required=(user_count == 0 and settings.allow_initial_setup),
        authenticated=user is not None,
        user=user,
    )


@router.post("/setup", response_model=LoginResponse, status_code=status.HTTP_201_CREATED)
def initial_setup(
    payload: SetupRequest,
    response: Response,
    settings: Annotated[Settings, Depends(get_settings)],
) -> LoginResponse:
    if not settings.allow_initial_setup:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Initial setup endpoint is disabled.",
        )

    with get_connection(settings.db_path) as conn:
        count_row = conn.execute("SELECT COUNT(*) AS cnt FROM users").fetchone()
        if count_row and count_row["cnt"] > 0:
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

    _set_session_cookie(response, settings, token)
    return LoginResponse(user=_row_to_user(user_row), expires_at=expires_at)


@router.post("/login", response_model=LoginResponse)
def login(
    payload: LoginRequest,
    response: Response,
    settings: Annotated[Settings, Depends(get_settings)],
) -> LoginResponse:
    with get_connection(settings.db_path) as conn:
        user_row = conn.execute(
            "SELECT * FROM users WHERE email = ?",
            (payload.email,),
        ).fetchone()
        if (
            user_row is None
            or not user_row["is_active"]
            or not verify_password(payload.password, user_row["password_hash"])
        ):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password",
            )
        token, expires_at = _create_session(conn, user_row["id"], settings.session_ttl_hours)

    _set_session_cookie(response, settings, token)
    return LoginResponse(user=_row_to_user(user_row), expires_at=expires_at)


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

    response.delete_cookie(key=settings.session_cookie_name, path="/")


@router.get("/me", response_model=UserResponse)
def get_me(user: Annotated[UserResponse, Depends(get_current_user)]) -> UserResponse:
    return user


@router.post("/users", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: CreateUserRequest,
    settings: Annotated[Settings, Depends(get_settings)],
    _: Annotated[UserResponse, Depends(require_admin)],
) -> UserResponse:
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
    return _row_to_user(row)


@router.get("/users", response_model=list[UserResponse])
def list_users(
    settings: Annotated[Settings, Depends(get_settings)],
    _: Annotated[UserResponse, Depends(require_admin)],
) -> list[UserResponse]:
    with get_connection(settings.db_path) as conn:
        rows = conn.execute("SELECT * FROM users ORDER BY id ASC").fetchall()
    return [_row_to_user(r) for r in rows]
