"""OpsNexus FastAPI application entry point."""

from __future__ import annotations

import logging
import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app import __version__
from app.config import Settings, load_settings
from app.db import (
    bootstrap_admin,
    check_db_ready,
    get_schema_version,
    init_db,
    purge_expired_sessions,
)
from app.deps import verify_metrics_access
from app.logging_utils import (
    configure_logging,
    correlation_id_var,
    log_event,
    request_id_var,
)
from app.rate_limit import RateLimiter
from app.routers import (
    applications,
    audit,
    auth,
    dashboard,
    incidents,
    kubernetes,
    observability,
    pipelines,
    releases,
)
from app.services.github import GitHubActionsService
from app.services.k8s import ReadOnlyKubernetesService
from app.services.metrics import (
    HTTP_REQUEST_DURATION_SECONDS,
    HTTP_REQUESTS_TOTAL,
    refresh_state_metrics,
    render_metrics,
)

CSP_POLICY = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data:; "
    "font-src 'self'; "
    "connect-src 'self'; "
    "frame-ancestors 'none'; "
    "base-uri 'self'; "
    "form-action 'self'"
)

# Swagger UI (/docs) and ReDoc (/redoc) load official assets from jsDelivr CDN.
DOCS_CSP_POLICY = (
    "default-src 'self'; "
    "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
    "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
    "img-src 'self' data: https://fastapi.tiangolo.com https://cdn.jsdelivr.net; "
    "font-src 'self' data: https://cdn.jsdelivr.net; "
    "connect-src 'self'; "
    "frame-ancestors 'none'; "
    "base-uri 'self'"
)


def _build_csp(base_csp: str, grafana_url: str) -> str:
    if grafana_url:
        return f"{base_csp}; frame-src 'self' {grafana_url}"
    return base_csp


def create_app(settings: Settings | None = None) -> FastAPI:
    cfg = settings or load_settings()
    logger = configure_logging(cfg.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        schema_ver = init_db(cfg.db_path)
        bootstrap_admin(cfg.db_path, cfg.admin_email, cfg.admin_name, cfg.admin_password)
        purged = purge_expired_sessions(cfg.db_path)
        log_event(
            logger,
            logging.INFO,
            "opsnexus_started",
            version=__version__,
            env=cfg.env,
            schema_version=schema_ver,
            purged_sessions=purged,
        )
        yield

    app = FastAPI(
        title="OpsNexus API",
        description="Build. Deploy. Monitor. Recover. — DevOps & Kubernetes Operations Platform",
        version=__version__,
        contact={
            "name": "Sridhar Nadhannagaru",
            "url": "https://github.com/SidlearnsGit/OpsNexus",
        },
        license_info={
            "name": "MIT",
            "url": "https://github.com/SidlearnsGit/OpsNexus/blob/master/LICENSE",
        },
        lifespan=lifespan,
    )
    app.state.settings = cfg
    app.state.k8s = ReadOnlyKubernetesService(cfg)
    app.state.github = GitHubActionsService(cfg)
    app.state.login_limiter = RateLimiter(
        cfg.login_rate_limit_max, cfg.login_rate_limit_window_seconds
    )
    app.state.setup_limiter = RateLimiter(
        cfg.setup_rate_limit_max, cfg.login_rate_limit_window_seconds
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "Authorization", "X-CSRF-Token", "X-Correlation-ID"],
    )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        log_event(
            logger,
            logging.ERROR,
            "unhandled_exception",
            method=request.method,
            path=request.url.path,
            error_type=type(exc).__name__,
        )
        return JSONResponse(
            status_code=500,
            content={
                "detail": "Internal server error",
                "request_id": request_id_var.get(),
            },
        )

    @app.middleware("http")
    async def security_and_metrics_middleware(request: Request, call_next):
        req_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:16]
        corr_id = request.headers.get("X-Correlation-ID") or req_id
        tok_req = request_id_var.set(req_id)
        tok_corr = correlation_id_var.set(corr_id)
        start = time.perf_counter()
        try:
            response = await call_next(request)
        finally:
            duration = time.perf_counter() - start
            route = request.scope.get("route")
            route_path = getattr(route, "path", "unmatched")
            status_str = "500"
            if "response" in locals():
                status_str = str(response.status_code)
            HTTP_REQUESTS_TOTAL.labels(
                method=request.method,
                path=route_path,
                status=status_str,
            ).inc()
            HTTP_REQUEST_DURATION_SECONDS.labels(
                method=request.method,
                path=route_path,
            ).observe(duration)

        response.headers.setdefault("X-Request-ID", req_id)
        response.headers.setdefault("X-Correlation-ID", corr_id)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault(
            "Permissions-Policy", "geolocation=(), microphone=(), camera=()"
        )
        is_docs = request.url.path in {"/docs", "/docs/oauth2-redirect", "/redoc"}
        csp = DOCS_CSP_POLICY if is_docs else _build_csp(CSP_POLICY, cfg.grafana_url)
        response.headers.setdefault("Content-Security-Policy", csp)
        if cfg.hsts_enabled:
            response.headers.setdefault(
                "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
            )
        request_id_var.reset(tok_req)
        correlation_id_var.reset(tok_corr)
        return response

    @app.get("/health/live", tags=["health"])
    def health_live() -> dict[str, str]:
        return {"status": "alive", "version": __version__}

    @app.get("/health/ready", tags=["health"])
    def health_ready() -> Response:
        if check_db_ready(cfg.db_path):
            return JSONResponse(
                status_code=200,
                content={
                    "status": "ready",
                    "database": "ok",
                    "schema_version": get_schema_version(cfg.db_path),
                },
            )
        return JSONResponse(
            status_code=503,
            content={"status": "not_ready", "database": "unreachable"},
        )

    @app.get("/metrics", tags=["monitoring"])
    def metrics(request: Request) -> Response:
        try:
            verify_metrics_access(request, cfg)
        except HTTPException as exc:
            return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})
        # Use cached K8s status so /metrics never blocks Prometheus scrapes
        k8s_connected = bool(app.state.k8s.get_status(use_cache=True).get("connected"))
        refresh_state_metrics(cfg.db_path, k8s_connected=k8s_connected)
        payload, content_type = render_metrics()
        return Response(content=payload, media_type=content_type)

    app.include_router(auth.router)
    app.include_router(dashboard.router)
    app.include_router(applications.router)
    app.include_router(releases.router)
    app.include_router(incidents.router)
    app.include_router(kubernetes.router)
    app.include_router(audit.router)
    app.include_router(pipelines.router)
    app.include_router(observability.router)

    return app


app = create_app()
