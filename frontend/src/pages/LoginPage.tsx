import { Activity, Pause, Play } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Navigate } from "react-router-dom";
import { ApiError } from "../api/client";
import { useAuth } from "../context/AuthContext";

function getInitialReducedMotion(): boolean {
  if (typeof window === "undefined" || typeof window.matchMedia !== "function") {
    return false;
  }
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

export function LoginPage() {
  const { user, setupRequired, loading, login, setup } = useAuth();
  const [email, setEmail] = useState("");
  const [fullName, setFullName] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [motionPaused, setMotionPaused] = useState<boolean>(getInitialReducedMotion);

  if (!loading && user) {
    return <Navigate to="/" replace />;
  }

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      if (setupRequired) {
        await setup(email, fullName, password);
      } else {
        await login(email, password);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Authentication failed");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className={`auth-screen ${motionPaused ? "auth-screen--paused" : ""}`}>
      <div className="auth-bg-layer" aria-hidden="true" />
      <div className="auth-overlay" aria-hidden="true" />
      <div className="auth-card-wrap">
        <div className="auth-card-glow" aria-hidden="true" />
        <div className="auth-card-glow-track" aria-hidden="true">
          <div className="auth-card-glow auth-card-glow--secondary" />
        </div>
        <div className="auth-card">
        <div className="auth-pill">
          <span className="auth-pill-dot" aria-hidden="true" />
          <span>Cloud-Native DevOps Platform</span>
        </div>
        <div className="brand" style={{ padding: 0, marginBottom: "1.35rem" }}>
          <div className="brand-mark">
            <Activity size={18} />
          </div>
          <div>
            <div className="brand-title">OpsNexus</div>
            <div className="brand-tag">Build. Deploy. Monitor. Recover.</div>
          </div>
        </div>

        <h1 className="page-title" style={{ fontSize: "1.25rem", marginBottom: "0.35rem" }}>
          {setupRequired ? "Initial Admin Setup" : "Sign in to OpsNexus"}
        </h1>
        <p className="page-subtitle" style={{ marginBottom: "1.25rem" }}>
          {setupRequired
            ? "Create the first administrator account for this OpsNexus instance."
            : "Enter your credentials to access the platform."}
        </p>

        {error && (
          <div className="alert alert-err" role="alert">
            {error}
          </div>
        )}

        <form onSubmit={(e) => void handleSubmit(e)} style={{ display: "grid", gap: "0.9rem" }}>
          {setupRequired && (
            <div className="field">
              <label htmlFor="full-name">Full Name</label>
              <input
                id="full-name"
                type="text"
                required
                minLength={2}
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                placeholder="Platform Admin"
              />
            </div>
          )}

          <div className="field">
            <label htmlFor="email">Email</label>
            <input
              id="email"
              type="email"
              required
              autoComplete="username"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="admin@opsnexus.local"
            />
          </div>

          <div className="field">
            <label htmlFor="password">Password</label>
            <input
              id="password"
              type="password"
              required
              minLength={setupRequired ? 8 : 1}
              autoComplete={setupRequired ? "new-password" : "current-password"}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder={setupRequired ? "Minimum 8 characters" : "Password"}
            />
          </div>

          <button className="btn btn-primary" type="submit" disabled={submitting}>
            {submitting
              ? "Please wait..."
              : setupRequired
                ? "Create Admin Account"
                : "Sign In"}
          </button>
        </form>
        </div>
      </div>

      <button
        type="button"
        className="auth-motion-toggle"
        aria-label={motionPaused ? "Play background motion" : "Pause background motion"}
        aria-pressed={motionPaused}
        onClick={() => setMotionPaused((prev) => !prev)}
      >
        {motionPaused ? <Play size={13} /> : <Pause size={13} />}
        <span>{motionPaused ? "Play" : "Pause"}</span>
      </button>
    </div>
  );
}
