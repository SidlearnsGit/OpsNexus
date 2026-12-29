import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AuthProvider } from "../context/AuthContext";
import { AuditPage } from "../pages/AuditPage";
import { KubernetesPage } from "../pages/KubernetesPage";

describe("AuditPage & KubernetesPage", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("renders audit log entries", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.includes("/api/v1/auth/status")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              setup_required: false,
              authenticated: true,
              user: {
                id: 1,
                email: "admin@opsnexus.local",
                full_name: "Ops Admin",
                role: "admin",
                is_active: true,
                created_at: "2026-12-28T00:00:00Z",
              },
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }
      return Promise.resolve(
        new Response(
          JSON.stringify([
            {
              id: 1,
              actor_id: 1,
              actor_email: "admin@opsnexus.local",
              action: "rollback.approve",
              resource_type: "rollback_request",
              resource_id: "7",
              result: "success",
              request_id: "req-abc123",
              ip_address: "127.0.0.1",
              details: '{"target_version":"1.0.0"}',
              created_at: "2026-12-29T10:00:00Z",
            },
          ]),
          { status: 200, headers: { "Content-Type": "application/json" } },
        ),
      );
    });

    render(
      <MemoryRouter>
        <AuthProvider>
          <AuditPage />
        </AuthProvider>
      </MemoryRouter>,
    );

    await waitFor(() => {
      expect(screen.getByText("rollback.approve")).toBeInTheDocument();
      expect(screen.getByText("req-abc123")).toBeInTheDocument();
    });
  });

  it("shows structured disconnected state on KubernetesPage", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.includes("/api/v1/auth/status")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              setup_required: false,
              authenticated: true,
              user: {
                id: 1,
                email: "admin@opsnexus.local",
                full_name: "Ops Admin",
                role: "admin",
                is_active: true,
                created_at: "2026-12-28T00:00:00Z",
              },
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }
      return Promise.resolve(
        new Response(
          JSON.stringify({
            connected: false,
            mode: "disabled",
            state: "disconnected",
            default_namespace: "opsnexus",
            server_version: null,
            message: "Kubernetes integration is disabled.",
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        ),
      );
    });

    render(
      <MemoryRouter>
        <AuthProvider>
          <KubernetesPage />
        </AuthProvider>
      </MemoryRouter>,
    );

    await waitFor(() => {
      expect(screen.getByText(/Cluster disconnected/i)).toBeInTheDocument();
      expect(screen.getByText(/Kubernetes integration is disabled/i)).toBeInTheDocument();
    });
  });
});
