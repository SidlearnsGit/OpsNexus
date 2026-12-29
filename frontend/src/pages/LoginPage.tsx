import { Pause, Play } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Navigate } from "react-router-dom";
import { ApiError } from "../api/client";
import { AuroraStarsCanvas } from "../components/AuroraStarsCanvas";
import { OpsNexusLogo } from "../components/OpsNexusLogo";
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
      <div className="auth-wave-illusion auth-wave-illusion--left" aria-hidden="true" />
      <div className="auth-wave-illusion auth-wave-illusion--right" aria-hidden="true" />
      <AuroraStarsCanvas paused={motionPaused} />
      <div className="auth-overlay" aria-hidden="true" />

      <div className="auth-card-wrap">
        <div className="auth-card-glow" aria-hidden="true" />
        <div className="auth-card-glow-track" aria-hidden="true">
          <div className="auth-card-glow auth-card-glow--secondary" />
        </div>

        <div className="auth-card">
          <div className="auth-brand-center">
            <OpsNexusLogo size={38} />
            <h1 className="auth-wordmark">OpsNexus</h1>
          </div>
          <p className="auth-setup-note">
            {setupRequired ? "Initial Admin Setup" : "Sign in to continue"}
          </p>

          {error && (
            <div className="alert alert-err" role="alert">
              {error}
            </div>
          )}

          <form onSubmit={(e) => void handleSubmit(e)} className="auth-form">
            {setupRequired && (
              <div className="field">
                <label className="sr-only" htmlFor="full-name">Full Name</label>
                <input
                  id="full-name"
                  type="text"
                  required
                  minLength={2}
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="Full Name"
                />
              </div>
            )}

            <div className="field">
              <label className="sr-only" htmlFor="email">Email</label>
              <input
                id="email"
                type="email"
                required
                autoComplete="username"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="Email"
              />
            </div>

            <div className="field">
              <label className="sr-only" htmlFor="password">Password</label>
              <input
                id="password"
                type="password"
                required
                minLength={setupRequired ? 8 : 1}
                autoComplete={setupRequired ? "new-password" : "current-password"}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder={setupRequired ? "Password (min 8 characters)" : "Password"}
              />
            </div>

            <button className="btn btn-primary auth-submit" type="submit" disabled={submitting}>
              {submitting
                ? "Please wait..."
                : setupRequired
                  ? "Create Admin Account"
                  : "Sign in"}
            </button>
          </form>
        </div>
      </div>

      <div className="auth-credit">© 2026 Sridhar Nadhannagaru</div>
      <button
        type="button"
        className="auth-motion-toggle"
        title={motionPaused ? "Play background motion" : "Pause background motion"}
        aria-label={motionPaused ? "Play background motion" : "Pause background motion"}
        aria-pressed={motionPaused}
        onClick={() => setMotionPaused((prev) => !prev)}
      >
        {motionPaused ? <Play size={15} /> : <Pause size={15} />}
      </button>
    </div>
  );
}
