"""Application configuration loaded strictly from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass, field


def _parse_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _parse_int(value: str | None, default: int, minimum: int = 1, maximum: int = 100000) -> int:
    if value is None or not value.strip():
        return default
    try:
        parsed = int(value.strip())
    except ValueError:
        return default
    return max(minimum, min(maximum, parsed))


def _parse_float(
    value: str | None, default: float, minimum: float = 0.0, maximum: float = 3600.0
) -> float:
    if value is None or not value.strip():
        return default
    try:
        parsed = float(value.strip())
    except ValueError:
        return default
    return max(minimum, min(maximum, parsed))


def _parse_csv(value: str | None, default: list[str]) -> list[str]:
    if not value:
        return list(default)
    return [item.strip() for item in value.split(",") if item.strip()]


@dataclass(frozen=True)
class Settings:
    env: str = field(default_factory=lambda: os.getenv("OPSNEXUS_ENV", "development"))
    log_level: str = field(default_factory=lambda: os.getenv("OPSNEXUS_LOG_LEVEL", "INFO").upper())
    db_path: str = field(
        default_factory=lambda: os.getenv("OPSNEXUS_DB_PATH", "./data/opsnexus.db")
    )
    backup_dir: str = field(
        default_factory=lambda: os.getenv("OPSNEXUS_BACKUP_DIR", "./data/backups")
    )
    backup_retention_count: int = field(
        default_factory=lambda: _parse_int(
            os.getenv("OPSNEXUS_BACKUP_RETENTION"), default=7, minimum=1, maximum=365
        )
    )
    cors_origins: list[str] = field(
        default_factory=lambda: _parse_csv(
            os.getenv("OPSNEXUS_CORS_ORIGINS"),
            ["http://localhost:5173", "http://127.0.0.1:5173"],
        )
    )
    trusted_proxies: list[str] = field(
        default_factory=lambda: _parse_csv(
            os.getenv("OPSNEXUS_TRUSTED_PROXIES"),
            ["127.0.0.1", "::1"],
        )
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
    csrf_cookie_name: str = "opsnexus_csrf"
    csrf_enabled: bool = field(
        default_factory=lambda: _parse_bool(os.getenv("OPSNEXUS_CSRF_ENABLED"), default=True)
    )
    hsts_enabled: bool = field(
        default_factory=lambda: _parse_bool(
            os.getenv("OPSNEXUS_HSTS_ENABLED"),
            default=_parse_bool(os.getenv("OPSNEXUS_COOKIE_SECURE"), default=False),
        )
    )
    login_rate_limit_max: int = field(
        default_factory=lambda: _parse_int(
            os.getenv("OPSNEXUS_LOGIN_RATE_LIMIT_MAX"), default=10, minimum=1, maximum=1000
        )
    )
    login_rate_limit_window_seconds: int = field(
        default_factory=lambda: _parse_int(
            os.getenv("OPSNEXUS_LOGIN_RATE_LIMIT_WINDOW_SECONDS"),
            default=60,
            minimum=1,
            maximum=3600,
        )
    )
    setup_rate_limit_max: int = field(
        default_factory=lambda: _parse_int(
            os.getenv("OPSNEXUS_SETUP_RATE_LIMIT_MAX"), default=5, minimum=1, maximum=100
        )
    )
    allow_initial_setup: bool = field(
        default_factory=lambda: _parse_bool(
            os.getenv("OPSNEXUS_ALLOW_INITIAL_SETUP"), default=True
        )
    )
    require_separate_rollback_approver: bool = field(
        default_factory=lambda: _parse_bool(
            os.getenv("OPSNEXUS_REQUIRE_SEPARATE_APPROVER"), default=True
        )
    )
    metrics_token: str = field(
        default_factory=lambda: os.getenv("OPSNEXUS_METRICS_TOKEN", "").strip()
    )
    metrics_allow_public: bool = field(
        default_factory=lambda: _parse_bool(
            os.getenv("OPSNEXUS_METRICS_ALLOW_PUBLIC"), default=False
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
    k8s_timeout_seconds: float = field(
        default_factory=lambda: _parse_float(
            os.getenv("OPSNEXUS_K8S_TIMEOUT_SECONDS"), default=5.0, minimum=0.5, maximum=30.0
        )
    )
    k8s_status_cache_ttl_seconds: float = field(
        default_factory=lambda: _parse_float(
            os.getenv("OPSNEXUS_K8S_STATUS_CACHE_TTL_SECONDS"),
            default=15.0,
            minimum=0.0,
            maximum=300.0,
        )
    )
    github_api_url: str = field(
        default_factory=lambda: os.getenv("OPSNEXUS_GITHUB_API_URL", "https://api.github.com")
        .strip()
        .rstrip("/")
    )
    github_repo: str = field(
        default_factory=lambda: os.getenv("OPSNEXUS_GITHUB_REPO", "SidlearnsGit/OpsNexus").strip()
    )
    github_token: str = field(
        default_factory=lambda: os.getenv("OPSNEXUS_GITHUB_TOKEN", "").strip()
    )
    github_dispatch_token: str = field(
        default_factory=lambda: os.getenv("OPSNEXUS_GITHUB_DISPATCH_TOKEN", "").strip()
    )
    github_workflow_file: str = field(
        default_factory=lambda: os.getenv("OPSNEXUS_GITHUB_WORKFLOW_FILE", "ci.yml").strip()
    )
    github_rollback_workflow: str = field(
        default_factory=lambda: os.getenv(
            "OPSNEXUS_GITHUB_ROLLBACK_WORKFLOW", "rollback.yml"
        ).strip()
    )
    github_timeout_seconds: float = field(
        default_factory=lambda: _parse_float(
            os.getenv("OPSNEXUS_GITHUB_TIMEOUT_SECONDS"), default=5.0, minimum=0.5, maximum=30.0
        )
    )
    prometheus_url: str = field(
        default_factory=lambda: os.getenv("OPSNEXUS_PROMETHEUS_URL", "").strip().rstrip("/")
    )
    alertmanager_url: str = field(
        default_factory=lambda: os.getenv("OPSNEXUS_ALERTMANAGER_URL", "").strip().rstrip("/")
    )
    grafana_url: str = field(
        default_factory=lambda: os.getenv("OPSNEXUS_GRAFANA_URL", "").strip().rstrip("/")
    )
    grafana_dashboard_uid: str = field(
        default_factory=lambda: os.getenv("OPSNEXUS_GRAFANA_DASHBOARD_UID", "opsnexus-overview")
        .strip()
        or "opsnexus-overview"
    )


def load_settings() -> Settings:
    return Settings()
