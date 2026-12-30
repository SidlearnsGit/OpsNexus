"""Integrated Observability routes (built-in metrics/alerts + optional Prometheus/Grafana)."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request, Response

from app.config import Settings
from app.deps import get_current_user, get_settings, require_operator
from app.schemas import UserResponse
from app.services.metrics import refresh_state_metrics, render_metrics
from app.services.observability import build_observability_summary

router = APIRouter(prefix="/api/v1/observability", tags=["observability"])


@router.get("/summary")
def observability_summary(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    _: Annotated[UserResponse, Depends(get_current_user)],
) -> dict[str, Any]:
    k8s_connected = bool(request.app.state.k8s.get_status(use_cache=True).get("connected"))
    return build_observability_summary(settings, k8s_connected=k8s_connected)


@router.get("/raw")
def observability_raw_metrics(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    _: Annotated[UserResponse, Depends(require_operator)],
) -> Response:
    k8s_connected = bool(request.app.state.k8s.get_status(use_cache=True).get("connected"))
    refresh_state_metrics(settings.db_path, k8s_connected=k8s_connected)
    payload, content_type = render_metrics()
    return Response(content=payload, media_type=content_type)
