"""Prometheus metrics instrumentation using a dedicated registry."""

from __future__ import annotations

from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Gauge,
    GCCollector,
    Histogram,
    ProcessCollector,
)
from prometheus_client import generate_latest as prom_generate_latest

from app.db import check_db_ready, get_connection, get_schema_version

REGISTRY = CollectorRegistry()
ProcessCollector(registry=REGISTRY)
GCCollector(registry=REGISTRY)

HTTP_REQUESTS_TOTAL = Counter(
    "opsnexus_http_requests_total",
    "Total HTTP requests handled by OpsNexus API",
    ["method", "path", "status"],
    registry=REGISTRY,
)

HTTP_REQUEST_DURATION_SECONDS = Histogram(
    "opsnexus_http_request_duration_seconds",
    "HTTP request latency in seconds",
    ["method", "path"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0),
    registry=REGISTRY,
)

APPLICATIONS_GAUGE = Gauge(
    "opsnexus_applications_total",
    "Registered applications grouped by deployment status",
    ["status"],
    registry=REGISTRY,
)

OPEN_INCIDENTS_GAUGE = Gauge(
    "opsnexus_incidents_open",
    "Unresolved incidents grouped by severity",
    ["severity"],
    registry=REGISTRY,
)

PENDING_ROLLBACKS_GAUGE = Gauge(
    "opsnexus_rollback_requests_pending",
    "Rollback requests awaiting human approval",
    registry=REGISTRY,
)

K8S_CONNECTED_GAUGE = Gauge(
    "opsnexus_kubernetes_connected",
    "Whether the read-only Kubernetes integration can reach a cluster (1=yes, 0=no)",
    registry=REGISTRY,
)

DB_READY_GAUGE = Gauge(
    "opsnexus_database_ready",
    "Whether SQLite database responds to SELECT 1 (1=yes, 0=no)",
    registry=REGISTRY,
)

DB_SCHEMA_VERSION_GAUGE = Gauge(
    "opsnexus_database_schema_version",
    "Current applied SQLite migration version",
    registry=REGISTRY,
)


def refresh_state_metrics(db_path: str, k8s_connected: bool) -> None:
    """Refresh database-derived gauges before serving /metrics."""
    for status_label in ("healthy", "degraded", "deploying", "failed", "unknown"):
        APPLICATIONS_GAUGE.labels(status=status_label).set(0)
    for sev in ("critical", "high", "medium", "low"):
        OPEN_INCIDENTS_GAUGE.labels(severity=sev).set(0)

    db_ok = check_db_ready(db_path)
    DB_READY_GAUGE.set(1 if db_ok else 0)
    DB_SCHEMA_VERSION_GAUGE.set(get_schema_version(db_path) if db_ok else 0)

    if db_ok:
        with get_connection(db_path) as conn:
            for row in conn.execute(
                """
                SELECT deployment_status, COUNT(*) AS cnt
                FROM applications GROUP BY deployment_status
                """
            ):
                APPLICATIONS_GAUGE.labels(status=row["deployment_status"]).set(row["cnt"])

            for row in conn.execute(
                """
                SELECT severity, COUNT(*) AS cnt FROM incidents
                WHERE status != 'resolved'
                GROUP BY severity
                """
            ):
                OPEN_INCIDENTS_GAUGE.labels(severity=row["severity"]).set(row["cnt"])

            pending_row = conn.execute(
                "SELECT COUNT(*) AS cnt FROM rollback_requests WHERE status = 'pending_approval'"
            ).fetchone()
            PENDING_ROLLBACKS_GAUGE.set(pending_row["cnt"] if pending_row else 0)

    K8S_CONNECTED_GAUGE.set(1 if k8s_connected else 0)


def render_metrics() -> tuple[bytes, str]:
    return prom_generate_latest(REGISTRY), CONTENT_TYPE_LATEST
