import { useCallback, useEffect, useState, type FormEvent } from "react";
import { apiRequest, ApiError } from "../api/client";
import { StatusBadge } from "../components/StatusBadge";
import { useAuth } from "../context/AuthContext";
import type { Role, User } from "../types";

export function UsersPage() {
  const { user: currentUser } = useAuth();
  const isAdmin = currentUser?.role === "admin";
  const [users, setUsers] = useState<User[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [email, setEmail] = useState("");
  const [fullName, setFullName] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState<Role>("viewer");

  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");

  const loadUsers = useCallback(async () => {
    if (!isAdmin) {
      return;
    }
    setLoading(true);
    try {
      const list = await apiRequest<User[]>("/api/v1/auth/users");
      setUsers(list);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load users");
    } finally {
      setLoading(false);
    }
  }, [isAdmin]);

  useEffect(() => {
    void loadUsers();
  }, [loadUsers]);

  const handleCreateUser = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setNotice(null);
    try {
      await apiRequest<User>("/api/v1/auth/users", {
        method: "POST",
        body: JSON.stringify({ email, full_name: fullName, password, role }),
      });
      setEmail("");
      setFullName("");
      setPassword("");
      setRole("viewer");
      setNotice("User created.");
      await loadUsers();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to create user");
    }
  };

  const handleUpdateUser = async (target: User, patch: { role?: Role; is_active?: boolean }) => {
    setError(null);
    setNotice(null);
    try {
      await apiRequest<User>(`/api/v1/auth/users/${target.id}`, {
        method: "PATCH",
        body: JSON.stringify(patch),
      });
      setNotice(`Updated ${target.email}.`);
      await loadUsers();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to update user");
    }
  };

  const handleChangePassword = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setNotice(null);
    try {
      await apiRequest<void>("/api/v1/auth/change-password", {
        method: "POST",
        body: JSON.stringify({
          current_password: currentPassword,
          new_password: newPassword,
        }),
      });
      setCurrentPassword("");
      setNewPassword("");
      setNotice("Password updated successfully.");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Password change failed");
    }
  };

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">{isAdmin ? "User Management" : "Account Settings"}</h1>
          <p className="page-subtitle">
            {isAdmin
              ? "Manage operators, viewers, role assignments, account status, and your password."
              : "Manage your OpsNexus account password."}
          </p>
        </div>
      </div>

      {error && <div className="alert alert-err" role="alert">{error}</div>}
      {notice && <div className="alert alert-ok">{notice}</div>}

      <div className="card" style={{ marginBottom: "1rem" }}>
        <h2 className="card-title">Change Your Password</h2>
        <form onSubmit={(e) => void handleChangePassword(e)}>
          <div className="form-grid">
            <div className="field">
              <label htmlFor="pw-current">Current Password</label>
              <input
                id="pw-current"
                type="password"
                required
                value={currentPassword}
                onChange={(e) => setCurrentPassword(e.target.value)}
                autoComplete="current-password"
              />
            </div>
            <div className="field">
              <label htmlFor="pw-new">New Password (min 10 characters)</label>
              <input
                id="pw-new"
                type="password"
                required
                minLength={10}
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                autoComplete="new-password"
              />
            </div>
          </div>
          <div style={{ marginTop: "0.9rem" }}>
            <button className="btn btn-primary" type="submit">Update Password</button>
          </div>
        </form>
      </div>

      {isAdmin && (
        <>
          <div className="card" style={{ marginBottom: "1rem" }}>
            <h2 className="card-title">Create User</h2>
            <form onSubmit={(e) => void handleCreateUser(e)}>
              <div className="form-grid">
                <div className="field">
                  <label htmlFor="usr-email">Email</label>
                  <input
                    id="usr-email"
                    type="email"
                    required
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="sre@opsnexus.local"
                  />
                </div>
                <div className="field">
                  <label htmlFor="usr-name">Full Name</label>
                  <input
                    id="usr-name"
                    required
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    placeholder="On-Call SRE"
                  />
                </div>
                <div className="field">
                  <label htmlFor="usr-pass">Temporary Password</label>
                  <input
                    id="usr-pass"
                    type="password"
                    required
                    minLength={10}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    autoComplete="new-password"
                  />
                </div>
                <div className="field">
                  <label htmlFor="usr-role">Role</label>
                  <select
                    id="usr-role"
                    value={role}
                    onChange={(e) => setRole(e.target.value as Role)}
                  >
                    <option value="viewer">viewer</option>
                    <option value="operator">operator</option>
                    <option value="admin">admin</option>
                  </select>
                </div>
              </div>
              <div style={{ marginTop: "0.9rem" }}>
                <button className="btn btn-primary" type="submit">Add User</button>
              </div>
            </form>
          </div>

          <div className="card">
            <h2 className="card-title">Directory</h2>
            {loading ? (
              <div className="empty-state">Loading users...</div>
            ) : users.length === 0 ? (
              <div className="empty-state">No users found.</div>
            ) : (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Name</th>
                      <th>Email</th>
                      <th>Role</th>
                      <th>Status</th>
                      <th>Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {users.map((u) => {
                      const isSelf = u.id === currentUser?.id;
                      return (
                        <tr key={u.id}>
                          <td>{u.full_name}{isSelf ? " (you)" : ""}</td>
                          <td className="mono">{u.email}</td>
                          <td>
                            <select
                              value={u.role}
                              disabled={isSelf}
                              aria-label={`Role for ${u.email}`}
                              onChange={(e) =>
                                void handleUpdateUser(u, { role: e.target.value as Role })
                              }
                            >
                              <option value="viewer">viewer</option>
                              <option value="operator">operator</option>
                              <option value="admin">admin</option>
                            </select>
                          </td>
                          <td>
                            <StatusBadge value={u.is_active ? "active" : "inactive"} />
                          </td>
                          <td>
                            <button
                              className={`btn btn-sm ${u.is_active ? "btn-danger" : "btn-primary"}`}
                              type="button"
                              disabled={isSelf}
                              onClick={() =>
                                void handleUpdateUser(u, { is_active: !u.is_active })
                              }
                            >
                              {u.is_active ? "Deactivate" : "Reactivate"}
                            </button>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </>
      )}
    </div>
  );
}
