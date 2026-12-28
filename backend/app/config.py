"""Application configuration loaded strictly from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass, field


def _parse_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _parse_int(value: str | None, default: int, minimum: int = 1, maximum: int = 10000) -> int:
    if value is None or not value.strip():
        return default
    try:
        parsed = int(value.strip())
    except ValueError:
        return default
    return max(minimum, min(maximum, parsed))


def _parse_origins(value: str | None) -> list[str]:
    if not value:
        return ["http://localhost:5173", "http://127.0.0.1:5173"]
    return [origin.strip() for origin in value.split(",") if origin.strip()]


@dataclass(frozen=True)
class Settings:
    env: str = field(default_factory=lambda: os.getenv("OPSNEXUS_ENV", "development"))
    db_path: str = field(
        default_factory=lambda: os.getenv("OPSNEXUS_DB_PATH", "./data/opsnexus.db")
    )
    cors_origins: list[str] = field(
        default_factory=lambda: _parse_origins(os.getenv("OPSNEXUS_CORS_ORIGINS"))
    )
    session_ttl_hours: int = field(
        default_factory=lambda: _parse_int(
            os.getenv("OPSNEXUS_SESSION_TTL_HOURS"), default=12, minimum=1, maximum=720
        )
    )
    cookie_secure: bool = field(
        default_factory=lambda: _parse_bool(os.getenv("OPSNEXUS_COOKIE_SECURE"), default=False)
    )
    session_cookie_name: str = "opsnexus_session"
    allow_initial_setup: bool = field(
        default_factory=lambda: _parse_bool(
            os.getenv("OPSNEXUS_ALLOW_INITIAL_SETUP"), default=True
        )
    )
    admin_email: str = field(default_factory=lambda: os.getenv("OPSNEXUS_ADMIN_EMAIL", "").strip())
    admin_name: str = field(
        default_factory=lambda: os.getenv("OPSNEXUS_ADMIN_NAME", "Admin").strip() or "Admin"
    )
    admin_password: str = field(default_factory=lambda: os.getenv("OPSNEXUS_ADMIN_PASSWORD", ""))
    k8s_mode: str = field(
        default_factory=lambda: os.getenv("OPSNEXUS_K8S_MODE", "auto").strip().lower()
    )
    k8s_namespace: str = field(
        default_factory=lambda: os.getenv("OPSNEXUS_K8S_NAMESPACE", "default").strip() or "default"
    )
    kubeconfig_path: str = field(
        default_factory=lambda: os.getenv("OPSNEXUS_KUBECONFIG_PATH", "").strip()
    )
    k8s_max_log_lines: int = field(
        default_factory=lambda: _parse_int(
            os.getenv("OPSNEXUS_K8S_MAX_LOG_LINES"), default=200, minimum=10, maximum=1000
        )
    )
    k8s_timeout_seconds: float = 5.0


def load_settings() -> Settings:
    return Settings()
