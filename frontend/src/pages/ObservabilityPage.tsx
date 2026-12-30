import { Activity, ExternalLink, RefreshCw } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { apiRequest, ApiError } from "../api/client";
import { StatusBadge } from "../components/StatusBadge";
import { useAuth } from "../context/AuthContext";
import type { ObservabilitySummary } from "../types";

type TabKey = "overview" | "alerts" | "grafana" | "raw";

export function ObservabilityPage() {
  const { canWrite } = useAuth();
  const [tab, setTab] = useState<TabKey>("overview");
  const [data, setData] = useState<ObservabilitySummary | null>(null);
  const [rawText, setRawText] = useState("");
  const [showEmbed, setShowEmbed] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadSummary = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiRequest<ObservabilitySummary>("/api/v1/observability/summary");
      setData(res);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load observability telemetry");
    } finally {
      setLoading(false);
    }
  }, []);

  const loadRaw = useCallback(async () => {
    if (!canWrite) {
      return;
    }
    setError(null);
    try {
      const resp = await fetch("/api/v1/observability/raw", { credentials: "include" });
      if (!resp.ok) {
        throw new Error(`HTTP ${resp.status}`);
      }
      setRawText(await resp.text());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load raw metrics");
    }
  }, [canWrite]);

  useEffect(() => {
    void loadSummary();
  }, [loadSummary]);

  useEffect(() => {
    if (tab === "raw" && canWrite && !rawText) {
      void loadRaw();
    }
  }, [tab, canWrite, rawText, loadRaw]);

  const maxBucket = Math.max(
    1,
    ...(data?.metrics.latency_buckets.map((b) => b.count) ?? [1]),
  );

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Observability</h1>
          <p className="page-subtitle">
            Built-in live Prometheus metrics, alert evaluation, and optional Grafana dashboard
            integration in one place.
          </p>
        </div>
        <button
          className="btn btn-icon"
          type="button"
          onClick={() => {
            void loadSummary();
            if (tab === "raw" && canWrite) {
              void loadRaw();
            }
          }}
          disabled={loading}
          aria-label="Refresh"
          title="Refresh"
        >
          <RefreshCw size={15} />
        </button>
      </div>

      {error && <div className="alert alert-err" role="alert">{error}</div>}

      <div className="tabs">
        <button
          type="button"
          className={`btn ${tab === "overview" ? "btn-primary" : ""}`}
          onClick={() => setTab("overview")}
        >
          Dashboards &amp; Metrics
        </button>
        <button
          type="button"
          className={`btn ${tab === "alerts" ? "btn-primary" : ""}`}
          onClick={() => setTab("alerts")}
        >
          Alerts ({data?.alerts.firing_count ?? 0} firing)
        </button>
        <button
          type="button"
          className={`btn ${tab === "grafana" ? "btn-primary" : ""}`}
          onClick={() => setTab("grafana")}
        >
          Prometheus &amp; Grafana
        </button>
        {canWrite && (
          <button
            type="button"
            className={`btn ${tab === "raw" ? "btn-primary" : ""}`}
            onClick={() => setTab("raw")}
          >
            Raw /metrics
          </button>
        )}
      </div>

      {loading && !data && (
        <div className="card">
          <div className="empty-state">Collecting live metrics...</div>
        </div>
      )}

      {data && tab === "overview" && (
        <>
          <div className="alert alert-ok" style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
            <Activity size={16} />
            <span>
              <strong>Live Built-in Telemetry</strong> — read directly from OpsNexus&apos;s
              in-process Prometheus registry (no external login required).
            </span>
          </div>

          <div className="card-grid">
            <div className="card">
              <div className="kpi-label">HTTP Requests</div>
              <div className="kpi-value">{data.metrics.requests_total}</div>
            </div>
            <div className="card">
              <div className="kpi-label">5xx Error Rate</div>
              <div className="kpi-value" style={{ color: data.metrics.error_rate_pct > 5 ? "var(--err)" : "var(--ok)" }}>
                {data.metrics.error_rate_pct}%
              </div>
            </div>
            <div className="card">
              <div className="kpi-label">Latency p95</div>
              <div className="kpi-value">{data.metrics.latency_p95_ms} ms</div>
              <div className="page-subtitle">
                p50 {data.metrics.latency_p50_ms} ms · p99 {data.metrics.latency_p99_ms} ms
              </div>
            </div>
            <div className="card">
              <div className="kpi-label">Active Alerts</div>
              <div className="kpi-value" style={{ color: data.alerts.firing_count > 0 ? "var(--err)" : "var(--ok)" }}>
                {data.alerts.firing_count}
              </div>
            </div>
            <div className="card">
              <div className="kpi-label">SQLite Schema</div>
              <div className="kpi-value">v{data.metrics.database_schema_version}</div>
              <div className="page-subtitle">
                {data.metrics.database_ready ? "Ready" : "Unavailable"}
              </div>
            </div>
            <div className="card">
              <div className="kpi-label">Process Memory</div>
              <div className="kpi-value">
                {data.metrics.process_memory_mb !== null
                  ? `${data.metrics.process_memory_mb} MB`
                  : "N/A"}
              </div>
              <div className="page-subtitle">
                {data.metrics.process_cpu_seconds !== null
                  ? `CPU ${data.metrics.process_cpu_seconds}s`
                  : "Collector unavailable on OS"}
              </div>
            </div>
          </div>

          <div className="two-col">
            <div className="card">
              <h2 className="card-title">Request Latency Distribution (Histogram)</h2>
              <div className="metric-bars">
                {data.metrics.latency_buckets.map((bucket) => (
                  <div key={bucket.label} className="metric-bar-row">
                    <span className="mono metric-bar-label">{bucket.label}</span>
                    <div className="metric-bar-track">
                      <div
                        className="metric-bar-fill"
                        style={{ width: `${Math.round((bucket.count / maxBucket) * 100)}%` }}
                      />
                    </div>
                    <span className="mono metric-bar-count">{bucket.count}</span>
                  </div>
                ))}
              </div>
            </div>

            <div className="card">
              <h2 className="card-title">Top API Endpoints</h2>
              {data.metrics.top_endpoints.length === 0 ? (
                <div className="empty-state">No endpoint samples recorded yet.</div>
              ) : (
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>Method</th>
                        <th>Route</th>
                        <th>Requests</th>
                        <th>5xx</th>
                      </tr>
                    </thead>
                    <tbody>
                      {data.metrics.top_endpoints.map((ep) => (
                        <tr key={`${ep.method}-${ep.path}`}>
                          <td className="mono">{ep.method}</td>
                          <td className="mono">{ep.path}</td>
                          <td className="mono">{ep.count}</td>
                          <td className="mono" style={{ color: ep.errors_5xx > 0 ? "var(--err)" : "inherit" }}>
                            {ep.errors_5xx}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </div>
        </>
      )}

      {data && tab === "alerts" && (
        <>
          <div className="card" style={{ marginBottom: "1rem" }}>
            <h2 className="card-title">Built-in Live Alert Rules</h2>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Alert</th>
                    <th>Severity</th>
                    <th>Status</th>
                    <th>Observed</th>
                    <th>Threshold</th>
                    <th>Description</th>
                  </tr>
                </thead>
                <tbody>
                  {data.alerts.rules.map((rule) => (
                    <tr key={rule.name}>
                      <td className="mono">{rule.name}</td>
                      <td><StatusBadge value={rule.severity} /></td>
                      <td><StatusBadge value={rule.status} /></td>
                      <td className="mono">{rule.value}</td>
                      <td className="mono">{rule.threshold}</td>
                      <td>{rule.description}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div className="two-col">
            <div className="card">
              <div className="inline-actions" style={{ justifyContent: "space-between", marginBottom: "0.65rem" }}>
                <h2 className="card-title" style={{ margin: 0 }}>External Prometheus Alerts</h2>
                <StatusBadge value={data.integrations.prometheus.status} />
              </div>
              <p className="page-subtitle">{data.integrations.prometheus.message}</p>
              {data.integrations.prometheus.alerts.length > 0 && (
                <ul className="note-list" style={{ marginTop: "0.65rem" }}>
                  {data.integrations.prometheus.alerts.map((a, idx) => (
                    <li key={`${a.name}-${idx}`} className="note-item">
                      <div className="inline-actions" style={{ justifyContent: "space-between" }}>
                        <strong className="mono">{a.name}</strong>
                        <StatusBadge value={a.state} />
                      </div>
                      {a.summary && <div className="page-subtitle">{a.summary}</div>}
                    </li>
                  ))}
                </ul>
              )}
            </div>

            <div className="card">
              <div className="inline-actions" style={{ justifyContent: "space-between", marginBottom: "0.65rem" }}>
                <h2 className="card-title" style={{ margin: 0 }}>External Alertmanager Alerts</h2>
                <StatusBadge value={data.integrations.alertmanager.status} />
              </div>
              <p className="page-subtitle">{data.integrations.alertmanager.message}</p>
              {data.integrations.alertmanager.alerts.length > 0 && (
                <ul className="note-list" style={{ marginTop: "0.65rem" }}>
                  {data.integrations.alertmanager.alerts.map((a, idx) => (
                    <li key={`${a.name}-${idx}`} className="note-item">
                      <div className="inline-actions" style={{ justifyContent: "space-between" }}>
                        <strong className="mono">{a.name}</strong>
                        <StatusBadge value={a.state} />
                      </div>
                      {a.summary && <div className="page-subtitle">{a.summary}</div>}
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </div>
        </>
      )}

      {data && tab === "grafana" && (
        <div className="card">
          <div className="card-grid" style={{ marginBottom: "1rem" }}>
            <div className="note-item">
              <div className="inline-actions" style={{ justifyContent: "space-between" }}>
                <strong>Prometheus</strong>
                <StatusBadge value={data.integrations.prometheus.status} />
              </div>
              <p className="page-subtitle" style={{ marginTop: "0.4rem" }}>
                {data.integrations.prometheus.message}
              </p>
              {data.integrations.prometheus.url && (
                <a className="btn btn-sm" style={{ marginTop: "0.5rem" }} href={data.integrations.prometheus.url} target="_blank" rel="noreferrer">
                  <span>Open Prometheus</span>
                  <ExternalLink size={13} />
                </a>
              )}
            </div>
            <div className="note-item">
              <div className="inline-actions" style={{ justifyContent: "space-between" }}>
                <strong>Alertmanager</strong>
                <StatusBadge value={data.integrations.alertmanager.status} />
              </div>
              <p className="page-subtitle" style={{ marginTop: "0.4rem" }}>
                {data.integrations.alertmanager.message}
              </p>
              {data.integrations.alertmanager.url && (
                <a className="btn btn-sm" style={{ marginTop: "0.5rem" }} href={data.integrations.alertmanager.url} target="_blank" rel="noreferrer">
                  <span>Open Alertmanager</span>
                  <ExternalLink size={13} />
                </a>
              )}
            </div>
            <div className="note-item">
              <div className="inline-actions" style={{ justifyContent: "space-between" }}>
                <strong>Grafana</strong>
                <StatusBadge value={data.integrations.grafana.status} />
              </div>
              <p className="page-subtitle" style={{ marginTop: "0.4rem" }}>
                {data.integrations.grafana.message}
              </p>
              {data.integrations.grafana.dashboard_url && (
                <div className="inline-actions" style={{ marginTop: "0.5rem" }}>
                  <a className="btn btn-sm" href={data.integrations.grafana.dashboard_url} target="_blank" rel="noreferrer">
                    <span>Open Dashboard</span>
                    <ExternalLink size={13} />
                  </a>
                  {data.integrations.grafana.status === "connected" && (
                    <button className="btn btn-primary btn-sm" type="button" onClick={() => setShowEmbed((v) => !v)}>
                      {showEmbed ? "Hide Embed" : "Embed Here"}
                    </button>
                  )}
                </div>
              )}
            </div>
          </div>

          {!data.integrations.grafana.configured && (
            <div className="alert alert-warn" style={{ marginBottom: 0 }}>
              Optional external integration: set <code>OPSNEXUS_PROMETHEUS_URL</code>,{" "}
              <code>OPSNEXUS_ALERTMANAGER_URL</code>, and <code>OPSNEXUS_GRAFANA_URL</code> when
              running the Docker Compose monitoring profile or K3s{" "}
              <code>kube-prometheus-stack</code>. Built-in dashboards and alerts above work without
              external tools.
            </div>
          )}

          {showEmbed && data.integrations.grafana.status === "connected" && (
            <iframe
              title="OpsNexus Grafana Dashboard"
              src={`${data.integrations.grafana.dashboard_url}?kiosk`}
              style={{
                width: "100%",
                height: "620px",
                border: "1px solid var(--border)",
                borderRadius: "10px",
                marginTop: "1rem",
                background: "#0b1220",
              }}
            />
          )}
        </div>
      )}

      {tab === "raw" && canWrite && (
        <div className="card">
          <div className="inline-actions" style={{ justifyContent: "space-between", marginBottom: "0.65rem" }}>
            <h2 className="card-title" style={{ margin: 0 }}>Raw Prometheus Exposition (/metrics)</h2>
            <button className="btn btn-sm" type="button" onClick={() => void loadRaw()}>
              Reload
            </button>
          </div>
          <pre className="log-box">{rawText || "(loading...)"}</pre>
        </div>
      )}
    </div>
  );
}
