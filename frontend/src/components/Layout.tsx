import {
  Activity,
  AlertTriangle,
  Boxes,
  ClipboardList,
  GitBranch,
  LayoutDashboard,
  LogOut,
  Server,
  Users,
  Workflow,
} from "lucide-react";
import { NavLink, Outlet } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { OpsNexusLogo } from "./OpsNexusLogo";
import { ProfileMenu } from "./ProfileMenu";

export function Layout() {
  const { user, logout, canWrite } = useAuth();

  const navItems = [
    { to: "/", label: "Dashboard", icon: LayoutDashboard, end: true },
    { to: "/applications", label: "Applications", icon: Boxes },
    { to: "/releases", label: "Releases", icon: GitBranch },
    { to: "/pipelines", label: "Pipelines", icon: Workflow },
    { to: "/observability", label: "Observability", icon: Activity },
    { to: "/incidents", label: "Incidents", icon: AlertTriangle },
    { to: "/kubernetes", label: "Kubernetes", icon: Server },
    ...(canWrite ? [{ to: "/audit", label: "Audit Log", icon: ClipboardList }] : []),
    { to: "/users", label: user?.role === "admin" ? "Users" : "Account", icon: Users },
  ];

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark brand-mark--logo">
            <OpsNexusLogo size={34} />
          </div>
          <div>
            <div className="brand-title">OpsNexus</div>
            <div className="brand-tag">Build. Deploy. Monitor. Recover.</div>
          </div>
        </div>

        <nav className="nav" aria-label="Primary navigation">
          {navItems.map(({ to, label, icon: Icon, end }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}
            >
              <Icon size={17} />
              <span>{label}</span>
            </NavLink>
          ))}
        </nav>

        <div className="sidebar-footer">
          <div className="user-meta">
            <div>{user?.full_name}</div>
            <div className="user-role">{user?.role}</div>
          </div>
          <button className="btn" type="button" onClick={() => void logout()}>
            <LogOut size={15} />
            <span>Sign out</span>
          </button>
          <div className="sidebar-credit">© 2026 Sridhar Nadhannagaru</div>
        </div>
      </aside>

      <main className="main-area">
        <div className="topbar-profile">
          <ProfileMenu />
        </div>
        <Outlet />
      </main>
    </div>
  );
}
