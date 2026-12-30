import { RefreshCw } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { apiRequest, ApiError } from "../api/client";
import { StatusBadge } from "../components/StatusBadge";
import type { K8sDeployment, K8sPod, K8sPodMetric, K8sService, K8sStatus } from "../types";

type TabKey = "deployments" | "pods" | "services" | "metrics";

export function KubernetesPage() {
  const [status, setStatus] = useState<K8sStatus | null>(null);
  const [namespace, setNamespace] = useState("opsnexus");
  const [tab, setTab] = useState<TabKey>("deployments");
  const [deployments, setDeployments] = useState<K8sDeployment[]>([]);
  const [pods, setPods] = useState<K8sPod[]>([]);
  const [services, setServices] = useState<K8sService[]>([]);
  const [metrics, setMetrics] = useState<K8sPodMetric[]>([]);
  const [metricsMessage, setMetricsMessage] = useState("");
  const [logView, setLogView] = useState<{ pod: string; logs: string } | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadStatus = useCallback(async () => {
    try {
      const s = await apiRequest<K8sStatus>("/api/v1/k8s/status");
      setStatus(s);
      if (s.default_namespace) {
        setNamespace((prev) => prev || s.default_namespace);
      }
      return s;
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to inspect Kubernetes status");
      return null;
    }
  }, []);

  const loadTab = useCallback(async (activeTab: TabKey, ns: string) => {
    setError(null);
    const query = `?namespace=${encodeURIComponent(ns)}`;
    try {
      if (activeTab === "deployments") {
        const res = await apiRequest<{ items: K8sDeployment[] }>(`/api/v1/k8s/deployments${query}`);
        setDeployments(res.items);
      } else if (activeTab === "pods") {
        const res = await apiRequest<{ items: K8sPod[] }>(`/api/v1/k8s/pods${query}`);
        setPods(res.items);
      } else if (activeTab === "services") {
        const res = await apiRequest<{ items: K8sService[] }>(`/api/v1/k8s/services${query}`);
        setServices(res.items);
      } else {
        const res = await apiRequest<{ available: boolean; message: string; items: K8sPodMetric[] }>(
          `/api/v1/k8s/metrics${query}`,
        );
        setMetrics(res.items);
        setMetricsMessage(res.available ? "" : res.message);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Kubernetes query failed");
    }
  }, []);

  const refreshAll = useCallback(async () => {
    setLoading(true);
    try {
      const s = await loadStatus();
      if (s?.connected) {
        await loadTab(tab, namespace);
      }
    } finally {
      setLoading(false);
    }
  }, [loadStatus, loadTab, tab, namespace]);

  useEffect(() => {
    void refreshAll();
  }, [refreshAll]);

  const handleViewLogs = async (pod: K8sPod) => {
    setError(null);
    try {
      const container = pod.containers[0] ? `&container=${encodeURIComponent(pod.containers[0])}` : "";
      const res = await apiRequest<{ pod: string; logs: string }>(
        `/api/v1/k8s/pods/${encodeURIComponent(pod.name)}/logs?namespace=${encodeURIComponent(namespace)}&tail_lines=100${container}`,
      );
      setLogView({ pod: res.pod, logs: res.logs || "(no logs returned)" });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to fetch pod logs");
    }
  };

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Kubernetes (Read-Only)</h1>
          <p className="page-subtitle">Inspect deployments, pods, services, logs, and resource metrics via read-only RBAC.</p>
        </div>
        <div className="inline-actions">
          <input
            value={namespace}
            onChange={(e) => setNamespace(e.target.value)}
            placeholder="namespace"
            aria-label="Kubernetes namespace"
            style={{ width: "160px" }}
          />
          <button
            className="btn btn-icon"
            type="button"
            onClick={() => void refreshAll()}
            aria-label="Refresh"
            title="Refresh"
          >
            <RefreshCw size={15} />
          </button>
        </div>
      </div>

      {status && !status.connected && (
        <div className="alert alert-warn">
          <strong>Cluster {status.state ?? "disconnected"} ({status.mode}):</strong> {status.message}
        </div>
      )}
      {status?.connected && (
        <div className="alert alert-ok">
          Connected via <strong>{status.mode}</strong> ({status.state ?? "connected"}) · Kubernetes{" "}
          {status.server_version ?? "unknown"} · Read-only RBAC enforced.
        </div>
      )}
      {loading && <div className="page-subtitle" style={{ marginBottom: "0.5rem" }}>Querying cluster...</div>}
      {error && <div className="alert alert-err" role="alert">{error}</div>}

      <div className="tabs">
        {(["deployments", "pods", "services", "metrics"] as TabKey[]).map((key) => (
          <button
            key={key}
            type="button"
            className={`btn ${tab === key ? "btn-primary" : ""}`}
            onClick={() => setTab(key)}
          >
            {key.charAt(0).toUpperCase() + key.slice(1)}
          </button>
        ))}
      </div>

      {status?.connected && tab === "deployments" && (
        <div className="card">
          {deployments.length === 0 ? (
            <div className="empty-state">No deployments found in namespace "{namespace}".</div>
          ) : (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr><th>Name</th><th>Ready</th><th>Available</th><th>Updated</th><th>Images</th></tr>
                </thead>
                <tbody>
                  {deployments.map((d) => (
                    <tr key={d.name}>
                      <td className="mono">{d.name}</td>
                      <td>{d.ready_replicas}/{d.replicas}</td>
                      <td>{d.available_replicas}</td>
                      <td>{d.updated_replicas}</td>
                      <td className="mono">{d.images.join(", ")}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {status?.connected && tab === "pods" && (
        <div className="card">
          {pods.length === 0 ? (
            <div className="empty-state">No pods found in namespace "{namespace}".</div>
          ) : (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr><th>Name</th><th>Phase</th><th>Ready</th><th>Restarts</th><th>Node</th><th>Logs</th></tr>
                </thead>
                <tbody>
                  {pods.map((p) => (
                    <tr key={p.name}>
                      <td className="mono">{p.name}</td>
                      <td><StatusBadge value={p.phase} /></td>
                      <td>{p.ready}</td>
                      <td>{p.restarts}</td>
                      <td className="mono">{p.node_name ?? "-"}</td>
                      <td>
                        <button className="btn btn-sm" type="button" onClick={() => void handleViewLogs(p)}>
                          View Logs
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {status?.connected && tab === "services" && (
        <div className="card">
          {services.length === 0 ? (
            <div className="empty-state">No services found in namespace "{namespace}".</div>
          ) : (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr><th>Name</th><th>Type</th><th>Cluster IP</th><th>Ports</th></tr>
                </thead>
                <tbody>
                  {services.map((s) => (
                    <tr key={s.name}>
                      <td className="mono">{s.name}</td>
                      <td>{s.type}</td>
                      <td className="mono">{s.cluster_ip}</td>
                      <td className="mono">
                        {s.ports.map((p) => `${p.port}->${p.target_port}/${p.protocol}`).join(", ")}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {status?.connected && tab === "metrics" && (
        <div className="card">
          {metricsMessage ? (
            <div className="empty-state">{metricsMessage}</div>
          ) : metrics.length === 0 ? (
            <div className="empty-state">No pod metrics available in namespace "{namespace}".</div>
          ) : (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr><th>Pod</th><th>Container</th><th>CPU</th><th>Memory</th></tr>
                </thead>
                <tbody>
                  {metrics.flatMap((m) =>
                    m.containers.map((c) => (
                      <tr key={`${m.pod}-${c.name}`}>
                        <td className="mono">{m.pod}</td>
                        <td className="mono">{c.name}</td>
                        <td className="mono">{c.cpu}</td>
                        <td className="mono">{c.memory}</td>
                      </tr>
                    )),
                  )}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {logView && (
        <div className="card" style={{ marginTop: "1rem" }}>
          <div className="inline-actions" style={{ justifyContent: "space-between", marginBottom: "0.65rem" }}>
            <h2 className="card-title" style={{ margin: 0 }}>Logs: {logView.pod} (last 100 lines)</h2>
            <button className="btn btn-sm" type="button" onClick={() => setLogView(null)}>Close</button>
          </div>
          <pre className="log-box">{logView.logs}</pre>
        </div>
      )}
    </div>
  );
}
