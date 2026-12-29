"""Dashboard summary aggregation route."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request

from app.config import Settings
from app.db import get_connection
from app.deps import get_current_user, get_settings
from app.routers.applications import row_to_application
from app.routers.incidents import INCIDENT_SELECT, build_incident_response
from app.routers.releases import RELEASE_SELECT, row_to_release
from app.schemas import DashboardSummary, UserResponse

router = APIRouter(prefix="/api/v1/dashboard", tags=["dashboard"])


@router.get("/summary", response_model=DashboardSummary)
def dashboard_summary(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    _: Annotated[UserResponse, Depends(get_current_user)],
) -> DashboardSummary:
    with get_connection(settings.db_path) as conn:
        app_rows = conn.execute("SELECT * FROM applications ORDER BY updated_at DESC").fetchall()
        apps = [row_to_application(r) for r in app_rows]

        incident_rows = conn.execute(
            f"{INCIDENT_SELECT} ORDER BY i.id DESC LIMIT 5"  # noqa: S608
        ).fetchall()
        recent_incidents = [
            build_incident_response(conn, r, include_notes=False) for r in incident_rows
        ]

        release_rows = conn.execute(
            f"{RELEASE_SELECT} ORDER BY r.id DESC LIMIT 5"  # noqa: S608
        ).fetchall()
        recent_releases = [row_to_release(r) for r in release_rows]

        sev_counts = {"critical": 0, "high": 0, "medium": 0, "low": 0}
        for row in conn.execute(
            """
            SELECT severity, COUNT(*) AS cnt FROM incidents
            WHERE status != 'resolved'
            GROUP BY severity
            """
        ):
            sev_counts[row["severity"]] = row["cnt"]

        pending_row = conn.execute(
            "SELECT COUNT(*) AS cnt FROM rollback_requests WHERE status = 'pending_approval'"
        ).fetchone()
        pending_rollbacks = pending_row["cnt"] if pending_row else 0

    k8s_status = request.app.state.k8s.get_status(use_cache=True)

    return DashboardSummary(
        applications_total=len(apps),
        applications_healthy=sum(1 for a in apps if a.deployment_status == "healthy"),
        applications_degraded=sum(1 for a in apps if a.deployment_status == "degraded"),
        applications_failed=sum(1 for a in apps if a.deployment_status == "failed"),
        open_incidents_total=sum(sev_counts.values()),
        open_incidents_by_severity=sev_counts,
        pending_rollbacks=pending_rollbacks,
        recent_incidents=recent_incidents,
        recent_releases=recent_releases,
        applications=apps,
        kubernetes_connected=bool(k8s_status.get("connected")),
        kubernetes_mode=str(k8s_status.get("mode", "unknown")),
        kubernetes_state=str(k8s_status.get("state", "disconnected")),
    )
