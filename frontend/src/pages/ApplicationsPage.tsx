import { Plus, Trash2 } from "lucide-react";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { apiRequest, ApiError } from "../api/client";
import { StatusBadge } from "../components/StatusBadge";
import { useAuth } from "../context/AuthContext";
import type { Application, DeploymentStatus, Environment, HealthStatus } from "../types";

export function ApplicationsPage() {
  const { canWrite } = useAuth();
  const [apps, setApps] = useState<Application[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [showForm, setShowForm] = useState(false);

  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [environment, setEnvironment] = useState<Environment>("development");
  const [namespace, setNamespace] = useState("opsnexus");
  const [currentVersion, setCurrentVersion] = useState("0.1.0");
  const [imageRef, setImageRef] = useState("");
  const [repoUrl, setRepoUrl] = useState("");
  const [healthUrl, setHealthUrl] = useState("");
  const [ownerTeam, setOwnerTeam] = useState("platform");
  const [deploymentStatus, setDeploymentStatus] = useState<DeploymentStatus>("unknown");
  const [healthStatus, setHealthStatus] = useState<HealthStatus>("unknown");

  const load = useCallback(async () => {
    try {
      const list = await apiRequest<Application[]>("/api/v1/applications");
      setApps(list);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load applications");
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const handleCreate = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setNotice(null);
    try {
      await apiRequest<Application>("/api/v1/applications", {
        method: "POST",
        body: JSON.stringify({
          name,
          description,
          environment,
          namespace,
          current_version: currentVersion,
          image_ref: imageRef,
          repo_url: repoUrl,
          health_url: healthUrl,
          owner_team: ownerTeam,
          deployment_status: deploymentStatus,
          health_status: healthStatus,
        }),
      });
      setName("");
      setDescription("");
      setImageRef("");
      setRepoUrl("");
      setHealthUrl("");
      setShowForm(false);
      setNotice("Application registered successfully.");
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to register application");
    }
  };

  const handleDelete = async (app: Application) => {
    if (!window.confirm(`Delete application "${app.name}" and its associated releases?`)) {
      return;
    }
    setError(null);
    try {
      await apiRequest<void>(`/api/v1/applications/${app.id}`, { method: "DELETE" });
      setNotice(`Deleted ${app.name}.`);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to delete application");
    }
  };

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Applications</h1>
          <p className="page-subtitle">Register and track service metadata, environments, versions, and health.</p>
        </div>
        {canWrite && (
          <button className="btn btn-primary" type="button" onClick={() => setShowForm((v) => !v)}>
            <Plus size={15} />
            <span>{showForm ? "Cancel" : "Register Application"}</span>
          </button>
        )}
      </div>

      {error && <div className="alert alert-err" role="alert">{error}</div>}
      {notice && <div className="alert alert-ok">{notice}</div>}

      {showForm && canWrite && (
        <div className="card" style={{ marginBottom: "1rem" }}>
          <h2 className="card-title">Register New Application</h2>
          <form onSubmit={(e) => void handleCreate(e)}>
            <div className="form-grid">
              <div className="field">
                <label htmlFor="app-name">Name</label>
                <input id="app-name" required value={name} onChange={(e) => setName(e.target.value)} placeholder="opsnexus-api" />
              </div>
              <div className="field">
                <label htmlFor="app-env">Environment</label>
                <select id="app-env" value={environment} onChange={(e) => setEnvironment(e.target.value as Environment)}>
                  <option value="development">development</option>
                  <option value="staging">staging</option>
                  <option value="production">production</option>
                </select>
              </div>
              <div className="field">
                <label htmlFor="app-ns">Kubernetes Namespace</label>
                <input id="app-ns" required value={namespace} onChange={(e) => setNamespace(e.target.value)} />
              </div>
              <div className="field">
                <label htmlFor="app-ver">Current Version</label>
                <input id="app-ver" required value={currentVersion} onChange={(e) => setCurrentVersion(e.target.value)} />
              </div>
              <div className="field">
                <label htmlFor="app-img">Container Image</label>
                <input id="app-img" required value={imageRef} onChange={(e) => setImageRef(e.target.value)} placeholder="docker.io/vensid007/opsnexus-backend:0.1.0" />
              </div>
              <div className="field">
                <label htmlFor="app-team">Owner Team</label>
                <input id="app-team" required value={ownerTeam} onChange={(e) => setOwnerTeam(e.target.value)} />
              </div>
              <div className="field">
                <label htmlFor="app-deploy-status">Deployment Status</label>
                <select id="app-deploy-status" value={deploymentStatus} onChange={(e) => setDeploymentStatus(e.target.value as DeploymentStatus)}>
                  <option value="unknown">unknown</option>
                  <option value="healthy">healthy</option>
                  <option value="deploying">deploying</option>
                  <option value="degraded">degraded</option>
                  <option value="failed">failed</option>
                </select>
              </div>
              <div className="field">
                <label htmlFor="app-health-status">Health Status</label>
                <select id="app-health-status" value={healthStatus} onChange={(e) => setHealthStatus(e.target.value as HealthStatus)}>
                  <option value="unknown">unknown</option>
                  <option value="healthy">healthy</option>
                  <option value="degraded">degraded</option>
                  <option value="down">down</option>
                </select>
              </div>
              <div className="field">
                <label htmlFor="app-repo">Repository URL</label>
                <input id="app-repo" type="url" value={repoUrl} onChange={(e) => setRepoUrl(e.target.value)} placeholder="https://github.com/..." />
              </div>
              <div className="field">
                <label htmlFor="app-health-url">Health URL</label>
                <input id="app-health-url" type="url" value={healthUrl} onChange={(e) => setHealthUrl(e.target.value)} placeholder="https://.../health/ready" />
              </div>
            </div>
            <div className="field" style={{ marginTop: "0.85rem" }}>
              <label htmlFor="app-desc">Description</label>
              <textarea id="app-desc" rows={2} value={description} onChange={(e) => setDescription(e.target.value)} />
            </div>
            <div style={{ marginTop: "1rem" }}>
              <button className="btn btn-primary" type="submit">Save Application</button>
            </div>
          </form>
        </div>
      )}

      <div className="card">
        {apps.length === 0 ? (
          <div className="empty-state">No applications registered yet.</div>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Name</th>
                  <th>Env</th>
                  <th>Namespace</th>
                  <th>Version</th>
                  <th>Image</th>
                  <th>Deployment</th>
                  <th>Health</th>
                  <th>Team</th>
                  {canWrite && <th>Actions</th>}
                </tr>
              </thead>
              <tbody>
                {apps.map((app) => (
                  <tr key={app.id}>
                    <td>
                      <div style={{ fontWeight: 600 }}>{app.name}</div>
                      {app.description && <div className="page-subtitle">{app.description}</div>}
                    </td>
                    <td>{app.environment}</td>
                    <td className="mono">{app.namespace}</td>
                    <td className="mono">{app.current_version}</td>
                    <td className="mono">{app.image_ref}</td>
                    <td><StatusBadge value={app.deployment_status} /></td>
                    <td><StatusBadge value={app.health_status} /></td>
                    <td>{app.owner_team}</td>
                    {canWrite && (
                      <td>
                        <button
                          className="btn btn-danger btn-sm"
                          type="button"
                          onClick={() => void handleDelete(app)}
                          aria-label={`Delete ${app.name}`}
                        >
                          <Trash2 size={14} />
                        </button>
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
