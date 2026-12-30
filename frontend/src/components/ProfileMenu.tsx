import { ArrowRight, User as UserIcon } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { StatusBadge } from "./StatusBadge";

export function ProfileMenu() {
  const { user } = useAuth();
  const [open, setOpen] = useState(false);

  if (!user) {
    return null;
  }

  return (
    <div
      className="profile-menu"
      onMouseEnter={() => setOpen(true)}
      onMouseLeave={() => setOpen(false)}
      onFocus={() => setOpen(true)}
      onBlur={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget as Node | null)) {
          setOpen(false);
        }
      }}
    >
      <button
        type="button"
        className="profile-trigger"
        aria-label="Open profile details"
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
      >
        <UserIcon size={17} />
      </button>

      {open && (
        <div className="profile-popover" role="region" aria-label="User profile details">
          <div className="profile-popover-header">
            <div>
              <div className="profile-popover-name">{user.full_name}</div>
              <div className="mono profile-popover-email">{user.email}</div>
            </div>
            <StatusBadge value={user.is_active ? "active" : "inactive"} />
          </div>

          <div className="profile-popover-details">
            <div className="profile-popover-row">
              <span className="profile-popover-label">Role</span>
              <StatusBadge value={user.role} />
            </div>
            <div className="profile-popover-row">
              <span className="profile-popover-label">User ID</span>
              <span className="mono">#{user.id}</span>
            </div>
            <div className="profile-popover-row">
              <span className="profile-popover-label">Member Since</span>
              <span className="mono">{new Date(user.created_at).toLocaleString()}</span>
            </div>
          </div>

          <Link
            to="/users"
            className="btn btn-primary btn-sm profile-popover-action"
            onClick={() => setOpen(false)}
          >
            <span>
              {user.role === "admin" ? "Account & User Settings" : "Change Password & Settings"}
            </span>
            <ArrowRight size={14} />
          </Link>
        </div>
      )}
    </div>
  );
}
