"""In-process Prometheus telemetry summary, alert evaluation & external tool probes."""

from __future__ import annotations

import math
from typing import Any

import httpx

from app.config import Settings
from app.services.metrics import REGISTRY, refresh_state_metrics


def _histogram_quantile(buckets: list[tuple[float, float]], q: float) -> float:
    """Compute approximate quantile (seconds) from cumulative Prometheus histogram buckets."""
    if not buckets:
        return 0.0
    total = buckets[-1][1]
    if total <= 0:
        return 0.0
    rank = q * total
    prev_bound = 0.0
    prev_count = 0.0
    for bound, count in buckets:
        if count >= rank:
            if math.isinf(bound):
                return prev_bound
            bucket_count = count - prev_count
            if bucket_count <= 0:
                return bound
            return prev_bound + (bound - prev_bound) * ((rank - prev_count) / bucket_count)
        if not math.isinf(bound):
            prev_bound = bound
        prev_count = count
    return prev_bound


def _collect_registry_snapshot() -> dict[str, Any]:
    requests_total = 0.0
    errors_5xx = 0.0
    endpoint_map: dict[tuple[str, str], dict[str, Any]] = {}
    bucket_totals: dict[float, float] = {}
    apps_by_status: dict[str, int] = {}
    incidents_by_sev: dict[str, int] = {}
    pending_rollbacks = 0
    db_ready = False
    db_schema_version = 0
    k8s_connected = False
    process_rss_bytes = 0.0
    process_cpu_seconds = 0.0

    for metric in REGISTRY.collect():
        name = metric.name
        if name in {"opsnexus_http_requests", "opsnexus_http_requests_total"}:
            for sample in metric.samples:
                if sample.name != "opsnexus_http_requests_total":
                    continue
                val = float(sample.value)
                method = sample.labels.get("method", "?")
                path = sample.labels.get("path", "?")
                status_code = sample.labels.get("status", "0")
                requests_total += val
                is_5xx = status_code.startswith("5")
                if is_5xx:
                    errors_5xx += val
                key = (method, path)
                entry = endpoint_map.setdefault(
                    key, {"method": method, "path": path, "count": 0, "errors_5xx": 0}
                )
                entry["count"] += int(round(val))
                if is_5xx:
                    entry["errors_5xx"] += int(round(val))
        elif name == "opsnexus_http_request_duration_seconds":
            for sample in metric.samples:
                if sample.name == "opsnexus_http_request_duration_seconds_bucket":
                    le_raw = sample.labels.get("le", "")
                    try:
                        le = float("inf") if le_raw == "+Inf" else float(le_raw)
                    except ValueError:
                        continue
                    bucket_totals[le] = bucket_totals.get(le, 0.0) + float(sample.value)
        elif name == "opsnexus_applications_total":
            for sample in metric.samples:
                st = sample.labels.get("status", "unknown")
                apps_by_status[st] = int(round(sample.value))
        elif name == "opsnexus_incidents_open":
            for sample in metric.samples:
                sev = sample.labels.get("severity", "unknown")
                incidents_by_sev[sev] = int(round(sample.value))
        elif name == "opsnexus_rollback_requests_pending":
            for sample in metric.samples:
                pending_rollbacks = int(round(sample.value))
        elif name == "opsnexus_database_ready":
            for sample in metric.samples:
                db_ready = sample.value >= 1.0
        elif name == "opsnexus_database_schema_version":
            for sample in metric.samples:
                db_schema_version = int(round(sample.value))
        elif name == "opsnexus_kubernetes_connected":
            for sample in metric.samples:
                k8s_connected = sample.value >= 1.0
        elif name == "process_resident_memory_bytes":
            for sample in metric.samples:
                process_rss_bytes = float(sample.value)
        elif name in {"process_cpu_seconds", "process_cpu_seconds_total"}:
            for sample in metric.samples:
                if sample.name == "process_cpu_seconds_total":
                    process_cpu_seconds = float(sample.value)

    sorted_buckets = sorted(bucket_totals.items(), key=lambda pair: pair[0])
    p50_ms = round(_histogram_quantile(sorted_buckets, 0.50) * 1000.0, 2)
    p95_ms = round(_histogram_quantile(sorted_buckets, 0.95) * 1000.0, 2)
    p99_ms = round(_histogram_quantile(sorted_buckets, 0.99) * 1000.0, 2)

    bucket_bars: list[dict[str, Any]] = []
    prev = 0.0
    for bound, cumulative in sorted_buckets:
        if math.isinf(bound):
            label = "+Inf"
        elif bound < 1:
            label = f"{int(bound * 1000)}ms"
        else:
            label = f"{bound:g}s"
        delta = max(0, int(round(cumulative - prev)))
        prev = cumulative
        bucket_bars.append({"label": label, "count": delta, "cumulative": int(round(cumulative))})

    error_rate_pct = round((errors_5xx / requests_total) * 100.0, 2) if requests_total > 0 else 0.0
    top_endpoints = sorted(endpoint_map.values(), key=lambda item: item["count"], reverse=True)[:10]

    return {
        "requests_total": int(round(requests_total)),
        "errors_5xx_total": int(round(errors_5xx)),
        "error_rate_pct": error_rate_pct,
        "latency_p50_ms": p50_ms,
        "latency_p95_ms": p95_ms,
        "latency_p99_ms": p99_ms,
        "latency_buckets": bucket_bars,
        "top_endpoints": top_endpoints,
        "applications_by_status": apps_by_status,
        "open_incidents_by_severity": incidents_by_sev,
        "pending_rollbacks": pending_rollbacks,
        "database_ready": db_ready,
        "database_schema_version": db_schema_version,
        "kubernetes_connected": k8s_connected,
        "process_memory_mb": round(process_rss_bytes / (1024 * 1024), 1)
        if process_rss_bytes > 0
        else None,
        "process_cpu_seconds": round(process_cpu_seconds, 2) if process_cpu_seconds > 0 else None,
    }


def _evaluate_builtin_alerts(snap: dict[str, Any]) -> list[dict[str, Any]]:
    crit_incidents = int(snap["open_incidents_by_severity"].get("critical", 0))
    return [
        {
            "name": "OpsNexusDatabaseNotReady",
            "severity": "critical",
            "status": "ok" if snap["database_ready"] else "firing",
            "value": "ready" if snap["database_ready"] else "down",
            "threshold": "database_ready == 1",
            "description": "SQLite readiness check status.",
            "runbook": "docs/TROUBLESHOOTING.md#6-database-persistence-failure",
        },
        {
            "name": "OpsNexusHighErrorRate",
            "severity": "high",
            "status": "firing" if snap["error_rate_pct"] > 5.0 else "ok",
            "value": f"{snap['error_rate_pct']}%",
            "threshold": "> 5%",
            "description": "Share of HTTP requests returning 5xx.",
            "runbook": "docs/TROUBLESHOOTING.md#4-failed-deployment",
        },
        {
            "name": "OpsNexusHighLatencyP95",
            "severity": "warning",
            "status": "firing" if snap["latency_p95_ms"] > 1000.0 else "ok",
            "value": f"{snap['latency_p95_ms']} ms",
            "threshold": "> 1000 ms",
            "description": "95th percentile HTTP request latency.",
            "runbook": "docs/TROUBLESHOOTING.md#7-high-cpumemory-usage",
        },
        {
            "name": "OpsNexusCriticalIncidentOpen",
            "severity": "critical",
            "status": "firing" if crit_incidents > 0 else "ok",
            "value": str(crit_incidents),
            "threshold": "> 0 open critical",
            "description": "Unresolved critical incidents in OpsNexus.",
            "runbook": "docs/INTERVIEW_DEMO.md",
        },
        {
            "name": "OpsNexusPendingRollbackApproval",
            "severity": "warning",
            "status": "firing" if snap["pending_rollbacks"] > 0 else "ok",
            "value": str(snap["pending_rollbacks"]),
            "threshold": "> 0 pending",
            "description": "Rollback requests awaiting independent human approval.",
            "runbook": "docs/GITOPS_WORKFLOW.md",
        },
        {
            "name": "OpsNexusKubernetesDisconnected",
            "severity": "warning",
            "status": "ok" if snap["kubernetes_connected"] else "firing",
            "value": "connected" if snap["kubernetes_connected"] else "disconnected",
            "threshold": "kubernetes_connected == 1",
            "description": "Read-only Kubernetes API connectivity (cached status).",
            "runbook": "docs/TROUBLESHOOTING.md#5-service-connectivity-failure",
        },
    ]


def _probe_prometheus(url: str) -> dict[str, Any]:
    if not url:
        return {
            "configured": False,
            "status": "unconfigured",
            "url": "",
            "message": "Set OPSNEXUS_PROMETHEUS_URL to pull external Prometheus alerts.",
            "alerts": [],
        }
    try:
        with httpx.Client(timeout=2.5) as client:
            resp = client.get(f"{url}/api/v1/alerts")
            resp.raise_for_status()
            payload = resp.json()
            raw_alerts = payload.get("data", {}).get("alerts", [])
            alerts = [
                {
                    "name": a.get("labels", {}).get("alertname", "unknown"),
                    "severity": a.get("labels", {}).get("severity", "info"),
                    "state": a.get("state", "unknown"),
                    "summary": a.get("annotations", {}).get("summary", ""),
                    "active_at": a.get("activeAt", ""),
                }
                for a in raw_alerts[:50]
            ]
            return {
                "configured": True,
                "status": "connected",
                "url": url,
                "message": f"Connected ({len(alerts)} active/pending alerts).",
                "alerts": alerts,
            }
    except httpx.HTTPError as exc:
        return {
            "configured": True,
            "status": "unreachable",
            "url": url,
            "message": f"Prometheus unreachable: {exc}",
            "alerts": [],
        }


def _probe_alertmanager(url: str) -> dict[str, Any]:
    if not url:
        return {
            "configured": False,
            "status": "unconfigured",
            "url": "",
            "message": "Set OPSNEXUS_ALERTMANAGER_URL to inspect routed Alertmanager alerts.",
            "alerts": [],
        }
    try:
        with httpx.Client(timeout=2.5) as client:
            resp = client.get(f"{url}/api/v2/alerts")
            resp.raise_for_status()
            raw_alerts = resp.json() if isinstance(resp.json(), list) else []
            alerts = [
                {
                    "name": a.get("labels", {}).get("alertname", "unknown"),
                    "severity": a.get("labels", {}).get("severity", "info"),
                    "state": a.get("status", {}).get("state", "unknown"),
                    "summary": a.get("annotations", {}).get("summary", ""),
                    "starts_at": a.get("startsAt", ""),
                }
                for a in raw_alerts[:50]
            ]
            return {
                "configured": True,
                "status": "connected",
                "url": url,
                "message": f"Connected ({len(alerts)} alerts).",
                "alerts": alerts,
            }
    except httpx.HTTPError as exc:
        return {
            "configured": True,
            "status": "unreachable",
            "url": url,
            "message": f"Alertmanager unreachable: {exc}",
            "alerts": [],
        }


def _probe_grafana(url: str, dashboard_uid: str) -> dict[str, Any]:
    if not url:
        return {
            "configured": False,
            "status": "unconfigured",
            "url": "",
            "dashboard_url": "",
            "message": "Set OPSNEXUS_GRAFANA_URL to link or embed Grafana dashboards.",
        }
    dashboard_url = f"{url}/d/{dashboard_uid}"
    try:
        with httpx.Client(timeout=2.5) as client:
            resp = client.get(f"{url}/api/health")
            resp.raise_for_status()
            return {
                "configured": True,
                "status": "connected",
                "url": url,
                "dashboard_url": dashboard_url,
                "message": "Grafana reachable and healthy.",
            }
    except httpx.HTTPError as exc:
        return {
            "configured": True,
            "status": "unreachable",
            "url": url,
            "dashboard_url": dashboard_url,
            "message": f"Grafana unreachable: {exc}",
        }


def build_observability_summary(settings: Settings, k8s_connected: bool) -> dict[str, Any]:
    """Return real in-process telemetry, evaluated alerts, and optional external tool status."""
    refresh_state_metrics(settings.db_path, k8s_connected=k8s_connected)
    snapshot = _collect_registry_snapshot()
    builtin_alerts = _evaluate_builtin_alerts(snapshot)
    firing_count = sum(1 for a in builtin_alerts if a["status"] == "firing")

    return {
        "source": "builtin_registry",
        "metrics": snapshot,
        "alerts": {
            "source": "builtin_evaluator",
            "firing_count": firing_count,
            "rules": builtin_alerts,
        },
        "integrations": {
            "prometheus": _probe_prometheus(settings.prometheus_url),
            "alertmanager": _probe_alertmanager(settings.alertmanager_url),
            "grafana": _probe_grafana(settings.grafana_url, settings.grafana_dashboard_uid),
        },
    }
