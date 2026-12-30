import { RefreshCw } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { apiRequest, ApiError } from "../api/client";
import { StatusBadge } from "../components/StatusBadge";
import type { DashboardSummary } from "../types";

export function DashboardPage() {
  const [data, setData] = useState<DashboardSummary | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setError(null);
    setLoading(true);
    try {
      const summary = await apiRequest<DashboardSummary>("/api/v1/dashboard/summary");
      setData(summary);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load dashboard");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Operations Dashboard</h1>
          <p className="page-subtitle">Real-time view of applications, releases, incidents, and cluster status.</p>
        </div>
        <button
          className="btn btn-icon"
          type="button"
          onClick={() => void load()}
          disabled={loading}
          aria-label="Refresh"
          title="Refresh"
        >
          <RefreshCw size={15} />
        </button>
      </div>

      {error && (
        <div className="alert alert-err" role="alert">
          {error}
        </div>
      )}

      {!data && loading && <div className="empty-state">Loading dashboard...</div>}

      {data && (
        <>
          <div className="card-grid">
            <div className="card">
              <div className="kpi-label">Applications</div>
              <div className="kpi-value">{data.applications_total}</div>
            </div>
            <div className="card">
              <div className="kpi-label">Healthy Deployments</div>
              <div className="kpi-value" style={{ color: "var(--ok)" }}>
                {data.applications_healthy}
              </div>
            </div>
            <div className="card">
              <div className="kpi-label">Open Incidents</div>
              <div className="kpi-value" style={{ color: data.open_incidents_total > 0 ? "var(--err)" : "var(--ok)" }}>
                {data.open_incidents_total}
              </div>
            </div>
            <div className="card">
              <div className="kpi-label">Pending Rollbacks</div>
              <div className="kpi-value" style={{ color: data.pending_rollbacks > 0 ? "var(--warn)" : "var(--text)" }}>
                {data.pending_rollbacks}
              </div>
            </div>
            <div className="card">
              <div className="kpi-label">Kubernetes API</div>
              <div style={{ marginTop: "0.55rem" }}>
                <StatusBadge value={data.kubernetes_connected ? "healthy" : "unknown"} />
                <div className="page-subtitle" style={{ marginTop: "0.35rem" }}>
                  {data.kubernetes_connected ? `Connected (${data.kubernetes_mode})` : `Disconnected (${data.kubernetes_mode})`}
                </div>
              </div>
            </div>
          </div>

          <div className="card" style={{ marginBottom: "1rem" }}>
            <div className="inline-actions" style={{ justifyContent: "space-between", marginBottom: "0.75rem" }}>
              <h2 className="card-title" style={{ margin: 0 }}>Registered Applications</h2>
              <Link to="/applications">Manage</Link>
            </div>
            {data.applications.length === 0 ? (
              <div className="empty-state">No applications registered yet. Register one from the Applications page.</div>
            ) : (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Name</th>
                      <th>Environment</th>
                      <th>Version</th>
                      <th>Deployment</th>
                      <th>Health</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.applications.map((app) => (
                      <tr key={app.id}>
                        <td>{app.name}</td>
                        <td>{app.environment}</td>
                        <td className="mono">{app.current_version}</td>
                        <td><StatusBadge value={app.deployment_status} /></td>
                        <td><StatusBadge value={app.health_status} /></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>

          <div className="two-col">
            <div className="card">
              <div className="inline-actions" style={{ justifyContent: "space-between", marginBottom: "0.75rem" }}>
                <h2 className="card-title" style={{ margin: 0 }}>Recent Incidents</h2>
                <Link to="/incidents">View all</Link>
              </div>
              {data.recent_incidents.length === 0 ? (
                <div className="empty-state">No incidents recorded.</div>
              ) : (
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>Title</th>
                        <th>Severity</th>
                        <th>Status</th>
                      </tr>
                    </thead>
                    <tbody>
                      {data.recent_incidents.map((inc) => (
                        <tr key={inc.id}>
                          <td>{inc.title}</td>
                          <td><StatusBadge value={inc.severity} /></td>
                          <td><StatusBadge value={inc.status} /></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>

            <div className="card">
              <div className="inline-actions" style={{ justifyContent: "space-between", marginBottom: "0.75rem" }}>
                <h2 className="card-title" style={{ margin: 0 }}>Recent Releases</h2>
                <Link to="/releases">View all</Link>
              </div>
              {data.recent_releases.length === 0 ? (
                <div className="empty-state">No releases tracked yet.</div>
              ) : (
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>Application</th>
                        <th>Version</th>
                        <th>Env</th>
                        <th>Status</th>
                      </tr>
                    </thead>
                    <tbody>
                      {data.recent_releases.map((rel) => (
                        <tr key={rel.id}>
                          <td>{rel.application_name}</td>
                          <td className="mono">{rel.version}</td>
                          <td>{rel.environment}</td>
                          <td><StatusBadge value={rel.status} /></td>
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
    </div>
  );
}
