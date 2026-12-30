import { ExternalLink, RefreshCw } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { apiRequest, ApiError } from "../api/client";
import { StatusBadge } from "../components/StatusBadge";
import type { PipelinesResponse } from "../types";

function formatDuration(seconds: number | null): string {
  if (seconds === null || Number.isNaN(seconds)) {
    return "-";
  }
  if (seconds < 60) {
    return `${seconds}s`;
  }
  const mins = Math.floor(seconds / 60);
  const rem = seconds % 60;
  return `${mins}m ${rem}s`;
}

function formatRunTimestamp(iso: string): string {
  if (!iso) {
    return "-";
  }
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) {
    return iso;
  }
  return date.toLocaleString();
}

export function PipelinesPage() {
  const [data, setData] = useState<PipelinesResponse | null>(null);
  const [branch, setBranch] = useState("");
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const params = new URLSearchParams({ page: String(page), per_page: "15" });
      if (branch.trim()) {
        params.set("branch", branch.trim());
      }
      const res = await apiRequest<PipelinesResponse>(`/api/v1/pipelines/runs?${params}`);
      setData(res);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load CI/CD workflow runs");
    } finally {
      setLoading(false);
    }
  }, [branch, page]);

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">CI/CD Pipelines</h1>
          <p className="page-subtitle">
            Read-only GitHub Actions workflow runs for {data?.repo || "configured repository"}.
          </p>
        </div>
        <div className="inline-actions">
          <input
            value={branch}
            onChange={(e) => {
              setBranch(e.target.value);
              setPage(1);
            }}
            placeholder="Filter by branch"
            aria-label="Filter workflow runs by branch"
            style={{ width: "170px" }}
          />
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
      </div>

      {error && <div className="alert alert-err" role="alert">{error}</div>}

      {data?.source === "github_live" && (
        <div className="alert alert-ok">
          <strong>Live GitHub data</strong> · Showing runs from <code>{data.repo}</code> (
          {data.total_count} total).
        </div>
      )}
      {data?.source === "unavailable" && (
        <div className="alert alert-warn">
          <strong>GitHub Actions integration unavailable:</strong> {data.message} No simulated runs
          are displayed.
        </div>
      )}

      <div className="card">
        {loading ? (
          <div className="empty-state">Loading workflow runs...</div>
        ) : !data || data.items.length === 0 ? (
          <div className="empty-state">
            {data?.source === "unavailable"
              ? "Configure OPSNEXUS_GITHUB_REPO and optional read-only OPSNEXUS_GITHUB_TOKEN to view live runs."
              : "No workflow runs found for the current filter."}
          </div>
        ) : (
          <>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Workflow</th>
                    <th>Branch</th>
                    <th>Commit</th>
                    <th>Event</th>
                    <th>Status</th>
                    <th>Date &amp; Time</th>
                    <th>Duration</th>
                    <th>Run Link</th>
                  </tr>
                </thead>
                <tbody>
                  {data.items.map((run) => (
                    <tr key={run.id}>
                      <td>{run.name}</td>
                      <td className="mono">{run.head_branch}</td>
                      <td className="mono">{run.head_sha.slice(0, 7)}</td>
                      <td>{run.event}</td>
                      <td>
                        <StatusBadge value={run.conclusion || run.status} />
                      </td>
                      <td className="mono">{formatRunTimestamp(run.created_at)}</td>
                      <td className="mono">{formatDuration(run.duration_seconds)}</td>
                      <td>
                        <a
                          href={run.html_url}
                          target="_blank"
                          rel="noreferrer"
                          className="btn btn-sm"
                        >
                          <span>View</span>
                          <ExternalLink size={13} />
                        </a>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="inline-actions" style={{ justifyContent: "space-between", marginTop: "0.9rem" }}>
              <span className="page-subtitle">Page {page}</span>
              <div className="inline-actions">
                <button
                  className="btn btn-sm"
                  type="button"
                  disabled={page <= 1}
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                >
                  Previous
                </button>
                <button
                  className="btn btn-sm"
                  type="button"
                  disabled={data.items.length < 15}
                  onClick={() => setPage((p) => p + 1)}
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
