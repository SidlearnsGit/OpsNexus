"""OpsNexus FastAPI application entry point."""

from __future__ import annotations

import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app import __version__
from app.config import Settings, load_settings
from app.db import bootstrap_admin, check_db_ready, init_db
from app.routers import applications, auth, dashboard, incidents, kubernetes, releases
from app.services.k8s import ReadOnlyKubernetesService
from app.services.metrics import (
    HTTP_REQUEST_DURATION_SECONDS,
    HTTP_REQUESTS_TOTAL,
    refresh_state_metrics,
    render_metrics,
)


def create_app(settings: Settings | None = None) -> FastAPI:
    cfg = settings or load_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        init_db(cfg.db_path)
        bootstrap_admin(cfg.db_path, cfg.admin_email, cfg.admin_name, cfg.admin_password)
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

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "Authorization"],
    )

    @app.middleware("http")
    async def security_and_metrics_middleware(request: Request, call_next):
        start = time.perf_counter()
        response = await call_next(request)
        duration = time.perf_counter() - start

        # Use route template rather than raw path to prevent high-cardinality Prometheus labels
        route = request.scope.get("route")
        route_path = getattr(route, "path", "unmatched")
        HTTP_REQUESTS_TOTAL.labels(
            method=request.method,
            path=route_path,
            status=str(response.status_code),
        ).inc()
        HTTP_REQUEST_DURATION_SECONDS.labels(
            method=request.method,
            path=route_path,
        ).observe(duration)

        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault(
            "Permissions-Policy", "geolocation=(), microphone=(), camera=()"
        )
        return response

    @app.get("/health/live", tags=["health"])
    def health_live() -> dict[str, str]:
        return {"status": "alive", "version": __version__}

    @app.get("/health/ready", tags=["health"])
    def health_ready() -> Response:
        if check_db_ready(cfg.db_path):
            return JSONResponse(status_code=200, content={"status": "ready", "database": "ok"})
        return JSONResponse(
            status_code=503,
            content={"status": "not_ready", "database": "unreachable"},
        )

    @app.get("/metrics", tags=["monitoring"])
    def metrics() -> Response:
        k8s_connected = bool(app.state.k8s.get_status().get("connected"))
        refresh_state_metrics(cfg.db_path, k8s_connected=k8s_connected)
        payload, content_type = render_metrics()
        return Response(content=payload, media_type=content_type)

    app.include_router(auth.router)
    app.include_router(dashboard.router)
    app.include_router(applications.router)
    app.include_router(releases.router)
    app.include_router(incidents.router)
    app.include_router(kubernetes.router)

    return app


app = create_app()
