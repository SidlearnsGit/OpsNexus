import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { apiRequest } from "../api/client";
import type { AuthStatus, User } from "../types";

interface AuthContextValue {
  user: User | null;
  setupRequired: boolean;
  loading: boolean;
  canWrite: boolean;
  refreshAuth: () => Promise<void>;
  login: (email: string, password: string) => Promise<void>;
  setup: (email: string, fullName: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [setupRequired, setSetupRequired] = useState(false);
  const [loading, setLoading] = useState(true);

  const refreshAuth = useCallback(async () => {
    try {
      const status = await apiRequest<AuthStatus>("/api/v1/auth/status");
      setUser(status.user);
      setSetupRequired(status.setup_required);
    } catch {
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refreshAuth();
  }, [refreshAuth]);

  const login = useCallback(async (email: string, password: string) => {
    const res = await apiRequest<{ user: User }>("/api/v1/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    });
    setUser(res.user);
    setSetupRequired(false);
  }, []);

  const setup = useCallback(async (email: string, fullName: string, password: string) => {
    const res = await apiRequest<{ user: User }>("/api/v1/auth/setup", {
      method: "POST",
      body: JSON.stringify({ email, full_name: fullName, password }),
    });
    setUser(res.user);
    setSetupRequired(false);
  }, []);

  const logout = useCallback(async () => {
    await apiRequest<void>("/api/v1/auth/logout", { method: "POST" });
    setUser(null);
  }, []);

  const canWrite = user?.role === "admin" || user?.role === "operator";

  return (
    <AuthContext.Provider
      value={{ user, setupRequired, loading, canWrite, refreshAuth, login, setup, logout }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside AuthProvider");
  }
  return ctx;
}
