import { RefreshCw } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { apiRequest, ApiError } from "../api/client";
import { StatusBadge } from "../components/StatusBadge";
import type { AuditLog, AuditResult } from "../types";

const PAGE_SIZE = 25;

function formatDetails(details: AuditLog["details"]): string {
  if (typeof details === "string") {
    return details;
  }
  try {
    return JSON.stringify(details);
  } catch {
    return String(details);
  }
}

export function AuditPage() {
  const [logs, setLogs] = useState<AuditLog[]>([]);
  const [actionFilter, setActionFilter] = useState("");
  const [resultFilter, setResultFilter] = useState<"" | AuditResult>("");
  const [search, setSearch] = useState("");
  const [offset, setOffset] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const params = new URLSearchParams({
        limit: String(PAGE_SIZE),
        offset: String(offset),
      });
      if (actionFilter.trim()) {
        params.set("action", actionFilter.trim());
      }
      if (resultFilter) {
        params.set("result", resultFilter);
      }
      if (search.trim()) {
        params.set("search", search.trim());
      }
      const res = await apiRequest<AuditLog[]>(`/api/v1/audit?${params}`);
      setLogs(res);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load audit log");
    } finally {
      setLoading(false);
    }
  }, [actionFilter, resultFilter, search, offset]);

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Audit Log</h1>
          <p className="page-subtitle">
            Immutable record of authentication, release, rollback, and administrative actions.
          </p>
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

      <div className="card" style={{ marginBottom: "1rem" }}>
        <div className="form-grid">
          <div className="field">
            <label htmlFor="audit-action">Action</label>
            <input
              id="audit-action"
              value={actionFilter}
              onChange={(e) => {
                setActionFilter(e.target.value);
                setOffset(0);
              }}
              placeholder="e.g. rollback.approve"
            />
          </div>
          <div className="field">
            <label htmlFor="audit-result">Result</label>
            <select
              id="audit-result"
              value={resultFilter}
              onChange={(e) => {
                setResultFilter(e.target.value as "" | AuditResult);
                setOffset(0);
              }}
            >
              <option value="">All results</option>
              <option value="success">success</option>
              <option value="failure">failure</option>
              <option value="denied">denied</option>
            </select>
          </div>
          <div className="field">
            <label htmlFor="audit-search">Search Actor / Resource / Request ID</label>
            <input
              id="audit-search"
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setOffset(0);
              }}
              placeholder="Filter logs..."
            />
          </div>
        </div>
      </div>

      {error && <div className="alert alert-err" role="alert">{error}</div>}

      <div className="card">
        {loading ? (
          <div className="empty-state">Loading audit entries...</div>
        ) : logs.length === 0 ? (
          <div className="empty-state">No audit events match the current filter.</div>
        ) : (
          <>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Time</th>
                    <th>Actor</th>
                    <th>Action</th>
                    <th>Resource</th>
                    <th>Result</th>
                    <th>Request ID</th>
                    <th>Details</th>
                  </tr>
                </thead>
                <tbody>
                  {logs.map((entry) => (
                    <tr key={entry.id}>
                      <td className="mono">{new Date(entry.created_at).toLocaleString()}</td>
                      <td className="mono">{entry.actor_email || "anonymous"}</td>
                      <td className="mono">{entry.action}</td>
                      <td className="mono">{entry.resource_type}:{entry.resource_id || "-"}</td>
                      <td>
                        <StatusBadge value={entry.result} />
                      </td>
                      <td className="mono">{entry.request_id || "-"}</td>
                      <td className="mono" style={{ maxWidth: "260px", overflow: "hidden", textOverflow: "ellipsis" }}>
                        {formatDetails(entry.details)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="inline-actions" style={{ justifyContent: "space-between", marginTop: "0.9rem" }}>
              <span className="page-subtitle">Showing offset {offset}</span>
              <div className="inline-actions">
                <button
                  className="btn btn-sm"
                  type="button"
                  disabled={offset === 0}
                  onClick={() => setOffset((v) => Math.max(0, v - PAGE_SIZE))}
                >
                  Previous
                </button>
                <button
                  className="btn btn-sm"
                  type="button"
                  disabled={logs.length < PAGE_SIZE}
                  onClick={() => setOffset((v) => v + PAGE_SIZE)}
                >
                  Next
                </button>
              </div>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
