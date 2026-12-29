import { useCallback, useEffect, useState, type FormEvent } from "react";
import { apiRequest, ApiError } from "../api/client";
import { StatusBadge } from "../components/StatusBadge";
import { useAuth } from "../context/AuthContext";
import type { Application, Incident, IncidentSeverity, IncidentStatus } from "../types";

export function IncidentsPage() {
  const { canWrite } = useAuth();
  const [apps, setApps] = useState<Application[]>([]);
  const [incidents, setIncidents] = useState<Incident[]>([]);
  const [filter, setFilter] = useState<string>("");
  const [severityFilter, setSeverityFilter] = useState<"" | IncidentSeverity>("");
  const [search, setSearch] = useState("");
  const [sort, setSort] = useState<"newest" | "oldest" | "updated_desc">("newest");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [title, setTitle] = useState("");
  const [severity, setSeverity] = useState<IncidentSeverity>("medium");
  const [applicationId, setApplicationId] = useState("");
  const [summary, setSummary] = useState("");

  const [noteDrafts, setNoteDrafts] = useState<Record<number, string>>({});
  const [resolutionDrafts, setResolutionDrafts] = useState<Record<number, string>>({});

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams({ sort, limit: "100" });
      if (filter) {
        params.set("status", filter);
      }
      if (severityFilter) {
        params.set("severity", severityFilter);
      }
      if (search.trim()) {
        params.set("search", search.trim());
      }
      const [appList, incList] = await Promise.all([
        apiRequest<Application[]>("/api/v1/applications"),
        apiRequest<Incident[]>(`/api/v1/incidents?${params}`),
      ]);
      setApps(appList);
      setIncidents(incList);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load incidents");
    } finally {
      setLoading(false);
    }
  }, [filter, severityFilter, search, sort]);

  useEffect(() => {
    void load();
  }, [load]);

  const handleCreate = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setNotice(null);
    try {
      await apiRequest<Incident>("/api/v1/incidents", {
        method: "POST",
        body: JSON.stringify({
          title,
          severity,
          application_id: applicationId ? Number(applicationId) : null,
          summary,
        }),
      });
      setTitle("");
      setSummary("");
      setNotice("Incident created.");
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to create incident");
    }
  };

  const handleStatusChange = async (inc: Incident, nextStatus: IncidentStatus) => {
    setError(null);
    try {
      await apiRequest<Incident>(`/api/v1/incidents/${inc.id}`, {
        method: "PATCH",
        body: JSON.stringify({
          status: nextStatus,
          resolution: nextStatus === "resolved" ? (resolutionDrafts[inc.id] ?? inc.resolution) : inc.resolution,
        }),
      });
      setNotice(`Incident #${inc.id} updated to ${nextStatus}.`);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to update incident");
    }
  };

  const handleAddNote = async (incidentId: number) => {
    const body = (noteDrafts[incidentId] ?? "").trim();
    if (body.length < 2) {
      return;
    }
    setError(null);
    try {
      await apiRequest(`/api/v1/incidents/${incidentId}/notes`, {
        method: "POST",
        body: JSON.stringify({ body }),
      });
      setNoteDrafts((prev) => ({ ...prev, [incidentId]: "" }));
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to add note");
    }
  };

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Incident Management</h1>
          <p className="page-subtitle">Track outages, severity, investigation notes, and resolution history.</p>
        </div>
        <div className="inline-actions" style={{ flexWrap: "wrap" }}>
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search title / summary"
            aria-label="Search incidents"
            style={{ width: "170px" }}
          />
          <select
            value={severityFilter}
            onChange={(e) => setSeverityFilter(e.target.value as "" | IncidentSeverity)}
            aria-label="Filter incidents by severity"
          >
            <option value="">All severities</option>
            <option value="critical">critical</option>
            <option value="high">high</option>
            <option value="medium">medium</option>
            <option value="low">low</option>
          </select>
          <select value={filter} onChange={(e) => setFilter(e.target.value)} aria-label="Filter incidents by status">
            <option value="">All statuses</option>
            <option value="open">Open</option>
            <option value="investigating">Investigating</option>
            <option value="mitigated">Mitigated</option>
            <option value="resolved">Resolved</option>
          </select>
          <select
            value={sort}
            onChange={(e) => setSort(e.target.value as "newest" | "oldest" | "updated_desc")}
            aria-label="Sort incidents"
          >
            <option value="newest">Newest</option>
            <option value="oldest">Oldest</option>
            <option value="updated_desc">Recently Updated</option>
          </select>
        </div>
      </div>

      {error && <div className="alert alert-err" role="alert">{error}</div>}
      {notice && <div className="alert alert-ok">{notice}</div>}

      {canWrite && (
        <div className="card" style={{ marginBottom: "1rem" }}>
          <h2 className="card-title">Log New Incident</h2>
          <form onSubmit={(e) => void handleCreate(e)}>
            <div className="form-grid">
              <div className="field">
                <label htmlFor="inc-title">Title</label>
                <input id="inc-title" required minLength={4} value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Pod CrashLoopBackOff in payments" />
              </div>
              <div className="field">
                <label htmlFor="inc-sev">Severity</label>
                <select id="inc-sev" value={severity} onChange={(e) => setSeverity(e.target.value as IncidentSeverity)}>
                  <option value="critical">critical</option>
                  <option value="high">high</option>
                  <option value="medium">medium</option>
                  <option value="low">low</option>
                </select>
              </div>
              <div className="field">
                <label htmlFor="inc-app">Affected Application</label>
                <select id="inc-app" value={applicationId} onChange={(e) => setApplicationId(e.target.value)}>
                  <option value="">Unassigned</option>
                  {apps.map((a) => (
                    <option key={a.id} value={a.id}>{a.name}</option>
                  ))}
                </select>
              </div>
            </div>
            <div className="field" style={{ marginTop: "0.85rem" }}>
              <label htmlFor="inc-summary">Summary</label>
              <textarea id="inc-summary" rows={2} value={summary} onChange={(e) => setSummary(e.target.value)} />
            </div>
            <div style={{ marginTop: "0.95rem" }}>
              <button className="btn btn-primary" type="submit">Create Incident</button>
            </div>
          </form>
        </div>
      )}

      <div style={{ display: "grid", gap: "1rem" }}>
        {loading ? (
          <div className="card"><div className="empty-state">Loading incidents...</div></div>
        ) : incidents.length === 0 ? (
          <div className="card"><div className="empty-state">No incidents match the current filter.</div></div>
        ) : (
          incidents.map((inc) => (
            <div key={inc.id} className="card">
              <div className="inline-actions" style={{ justifyContent: "space-between" }}>
                <div>
                  <strong>#{inc.id} {inc.title}</strong>
                  {inc.application_name && (
                    <span className="page-subtitle" style={{ marginLeft: "0.6rem" }}>
                      ({inc.application_name})
                    </span>
                  )}
                </div>
                <div className="inline-actions">
                  <StatusBadge value={inc.severity} />
                  <StatusBadge value={inc.status} />
                </div>
              </div>
              {inc.summary && <p style={{ margin: "0.55rem 0", fontSize: "0.9rem" }}>{inc.summary}</p>}
              {inc.resolution && (
                <div className="alert alert-ok" style={{ marginTop: "0.6rem" }}>
                  Resolution: {inc.resolution}
                </div>
              )}

              {canWrite && (
                <div className="inline-actions" style={{ marginTop: "0.75rem" }}>
                  <input
                    style={{ flex: 1, minWidth: "200px" }}
                    value={resolutionDrafts[inc.id] ?? inc.resolution}
                    onChange={(e) => setResolutionDrafts((prev) => ({ ...prev, [inc.id]: e.target.value }))}
                    placeholder="Resolution summary before marking resolved"
                  />
                  <select
                    value={inc.status}
                    onChange={(e) => void handleStatusChange(inc, e.target.value as IncidentStatus)}
                    aria-label={`Update status for incident ${inc.id}`}
                  >
                    <option value="open">open</option>
                    <option value="investigating">investigating</option>
                    <option value="mitigated">mitigated</option>
                    <option value="resolved">resolved</option>
                  </select>
                </div>
              )}

              <ul className="note-list">
                {inc.notes.map((n) => (
                  <li key={n.id} className="note-item">
                    <div className="note-meta">
                      {n.author_name ?? "unknown"} · {new Date(n.created_at).toLocaleString()}
                    </div>
                    <div>{n.body}</div>
                  </li>
                ))}
              </ul>

              {canWrite && (
                <div className="inline-actions" style={{ marginTop: "0.75rem" }}>
                  <input
                    style={{ flex: 1 }}
                    value={noteDrafts[inc.id] ?? ""}
                    onChange={(e) => setNoteDrafts((prev) => ({ ...prev, [inc.id]: e.target.value }))}
                    placeholder="Add investigation note..."
                  />
                  <button className="btn btn-sm" type="button" onClick={() => void handleAddNote(inc.id)}>
                    Add Note
                  </button>
                </div>
              )}
            </div>
          ))
        )}
      </div>
    </div>
  );
}
