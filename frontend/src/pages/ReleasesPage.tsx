import { useCallback, useEffect, useState, type FormEvent } from "react";
import { apiRequest, ApiError } from "../api/client";
import { StatusBadge } from "../components/StatusBadge";
import { useAuth } from "../context/AuthContext";
import type { Application, Environment, Release, ReleaseStatus, RollbackRequest } from "../types";

export function ReleasesPage() {
  const { canWrite } = useAuth();
  const [apps, setApps] = useState<Application[]>([]);
  const [releases, setReleases] = useState<Release[]>([]);
  const [rollbacks, setRollbacks] = useState<RollbackRequest[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [appId, setAppId] = useState("");
  const [version, setVersion] = useState("");
  const [imageRef, setImageRef] = useState("");
  const [environment, setEnvironment] = useState<Environment>("staging");
  const [commitSha, setCommitSha] = useState("");
  const [status, setStatus] = useState<ReleaseStatus>("pending");
  const [notes, setNotes] = useState("");

  const [rbReason, setRbReason] = useState("");
  const [rbTargetId, setRbTargetId] = useState<number | null>(null);
  const [decisionNote, setDecisionNote] = useState("");
  const [confirmedMap, setConfirmedMap] = useState<Record<number, boolean>>({});

  const load = useCallback(async () => {
    try {
      const [appList, relList, rbList] = await Promise.all([
        apiRequest<Application[]>("/api/v1/applications"),
        apiRequest<Release[]>("/api/v1/releases"),
        apiRequest<RollbackRequest[]>("/api/v1/releases/rollbacks"),
      ]);
      setApps(appList);
      setReleases(relList);
      setRollbacks(rbList);
      if (!appId && appList.length > 0) {
        setAppId(String(appList[0].id));
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load releases");
    }
  }, [appId]);

  useEffect(() => {
    void load();
  }, [load]);

  const handleCreateRelease = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setNotice(null);
    try {
      await apiRequest<Release>("/api/v1/releases", {
        method: "POST",
        body: JSON.stringify({
          application_id: Number(appId),
          version,
          image_ref: imageRef,
          environment,
          commit_sha: commitSha,
          status,
          notes,
        }),
      });
      setVersion("");
      setImageRef("");
      setCommitSha("");
      setNotes("");
      setNotice("Release recorded.");
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to create release");
    }
  };

  const handleRequestRollback = async (release: Release) => {
    if (rbReason.trim().length < 5) {
      setError("Enter a rollback reason (at least 5 characters) before submitting.");
      return;
    }
    setError(null);
    try {
      await apiRequest<RollbackRequest>("/api/v1/releases/rollbacks", {
        method: "POST",
        body: JSON.stringify({
          application_id: release.application_id,
          target_release_id: release.id,
          reason: rbReason,
        }),
      });
      setRbReason("");
      setRbTargetId(null);
      setNotice(`Rollback requested to ${release.application_name} ${release.version}. Awaiting approval.`);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Rollback request failed");
    }
  };

  const handleDecision = async (rb: RollbackRequest, decision: "approve" | "reject") => {
    if (!confirmedMap[rb.id]) {
      setError("Check the explicit approval confirmation box before applying this decision.");
      return;
    }
    if (decisionNote.trim().length < 3) {
      setError("Provide a decision note (at least 3 characters).");
      return;
    }
    setError(null);
    try {
      await apiRequest<RollbackRequest>(`/api/v1/releases/rollbacks/${rb.id}/decision`, {
        method: "POST",
        body: JSON.stringify({
          decision,
          decision_note: decisionNote,
          confirmed: true,
        }),
      });
      setDecisionNote("");
      setNotice(`Rollback #${rb.id} ${decision === "approve" ? "approved and recorded" : "rejected"}.`);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Decision failed");
    }
  };

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Release Management</h1>
          <p className="page-subtitle">Track image versions, rollout status, and human-approved rollback requests.</p>
        </div>
      </div>

      {error && <div className="alert alert-err" role="alert">{error}</div>}
      {notice && <div className="alert alert-ok">{notice}</div>}

      {canWrite && apps.length > 0 && (
        <div className="card" style={{ marginBottom: "1rem" }}>
          <h2 className="card-title">Record Release</h2>
          <form onSubmit={(e) => void handleCreateRelease(e)}>
            <div className="form-grid">
              <div className="field">
                <label htmlFor="rel-app">Application</label>
                <select id="rel-app" value={appId} onChange={(e) => setAppId(e.target.value)} required>
                  {apps.map((a) => (
                    <option key={a.id} value={a.id}>{a.name}</option>
                  ))}
                </select>
              </div>
              <div className="field">
                <label htmlFor="rel-ver">Version</label>
                <input id="rel-ver" required value={version} onChange={(e) => setVersion(e.target.value)} placeholder="1.0.0" />
              </div>
              <div className="field">
                <label htmlFor="rel-img">Image Reference</label>
                <input id="rel-img" required value={imageRef} onChange={(e) => setImageRef(e.target.value)} placeholder="docker.io/vensid007/opsnexus-backend:1.0.0" />
              </div>
              <div className="field">
                <label htmlFor="rel-env">Environment</label>
                <select id="rel-env" value={environment} onChange={(e) => setEnvironment(e.target.value as Environment)}>
                  <option value="development">development</option>
                  <option value="staging">staging</option>
                  <option value="production">production</option>
                </select>
              </div>
              <div className="field">
                <label htmlFor="rel-sha">Commit SHA</label>
                <input id="rel-sha" value={commitSha} onChange={(e) => setCommitSha(e.target.value)} placeholder="abc1234" />
              </div>
              <div className="field">
                <label htmlFor="rel-status">Status</label>
                <select id="rel-status" value={status} onChange={(e) => setStatus(e.target.value as ReleaseStatus)}>
                  <option value="pending">pending</option>
                  <option value="rolling_out">rolling_out</option>
                  <option value="deployed">deployed</option>
                  <option value="failed">failed</option>
                </select>
              </div>
            </div>
            <div className="field" style={{ marginTop: "0.85rem" }}>
              <label htmlFor="rel-notes">Notes</label>
              <input id="rel-notes" value={notes} onChange={(e) => setNotes(e.target.value)} placeholder="Summary of changes" />
            </div>
            <div style={{ marginTop: "0.95rem" }}>
              <button className="btn btn-primary" type="submit">Add Release</button>
            </div>
          </form>
        </div>
      )}

      <div className="card" style={{ marginBottom: "1rem" }}>
        <h2 className="card-title">Release History</h2>
        {releases.length === 0 ? (
          <div className="empty-state">No releases recorded yet.</div>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Application</th>
                  <th>Version</th>
                  <th>Image</th>
                  <th>Env</th>
                  <th>Commit</th>
                  <th>Status</th>
                  {canWrite && <th>Rollback</th>}
                </tr>
              </thead>
              <tbody>
                {releases.map((rel) => (
                  <tr key={rel.id}>
                    <td>{rel.application_name}</td>
                    <td className="mono">{rel.version}</td>
                    <td className="mono">{rel.image_ref}</td>
                    <td>{rel.environment}</td>
                    <td className="mono">{rel.commit_sha || "-"}</td>
                    <td><StatusBadge value={rel.status} /></td>
                    {canWrite && (
                      <td>
                        {rbTargetId === rel.id ? (
                          <div style={{ display: "grid", gap: "0.4rem", minWidth: "210px" }}>
                            <input
                              value={rbReason}
                              onChange={(e) => setRbReason(e.target.value)}
                              placeholder="Reason for rollback"
                            />
                            <div className="inline-actions">
                              <button className="btn btn-danger btn-sm" type="button" onClick={() => void handleRequestRollback(rel)}>
                                Submit Request
                              </button>
                              <button className="btn btn-sm" type="button" onClick={() => setRbTargetId(null)}>
                                Cancel
                              </button>
                            </div>
                          </div>
                        ) : (
                          <button className="btn btn-sm" type="button" onClick={() => setRbTargetId(rel.id)}>
                            Request Rollback
                          </button>
                        )}
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <div className="card">
        <h2 className="card-title">Rollback Approval Queue</h2>
        {rollbacks.length === 0 ? (
          <div className="empty-state">No rollback requests.</div>
        ) : (
          <div style={{ display: "grid", gap: "0.9rem" }}>
            {rollbacks.map((rb) => (
              <div key={rb.id} className="note-item">
                <div className="inline-actions" style={{ justifyContent: "space-between" }}>
                  <div>
                    <strong>#{rb.id} {rb.application_name}</strong>{" "}
                    <span className="mono">→ {rb.target_version}</span>
                  </div>
                  <StatusBadge value={rb.status} />
                </div>
                <div className="page-subtitle" style={{ marginTop: "0.3rem" }}>
                  Reason: {rb.reason}
                </div>
                {rb.decision_note && (
                  <div className="note-meta" style={{ marginTop: "0.3rem" }}>
                    Decision by {rb.approved_by_name ?? "unknown"}: {rb.decision_note}
                  </div>
                )}
                {canWrite && rb.status === "pending_approval" && (
                  <div style={{ marginTop: "0.7rem", display: "grid", gap: "0.55rem" }}>
                    <input
                      value={decisionNote}
                      onChange={(e) => setDecisionNote(e.target.value)}
                      placeholder="Approval/rejection note (required)"
                    />
                    <label className="checkbox-row">
                      <input
                        type="checkbox"
                        checked={Boolean(confirmedMap[rb.id])}
                        onChange={(e) =>
                          setConfirmedMap((prev) => ({ ...prev, [rb.id]: e.target.checked }))
                        }
                      />
                      <span>I explicitly confirm this rollback decision.</span>
                    </label>
                    <div className="inline-actions">
                      <button className="btn btn-primary btn-sm" type="button" onClick={() => void handleDecision(rb, "approve")}>
                        Approve &amp; Roll Back
                      </button>
                      <button className="btn btn-danger btn-sm" type="button" onClick={() => void handleDecision(rb, "reject")}>
                        Reject
                      </button>
                    </div>
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
