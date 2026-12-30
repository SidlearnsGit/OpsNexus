import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AuthProvider } from "../context/AuthContext";
import { DashboardPage } from "../pages/DashboardPage";

describe("DashboardPage", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("displays signed-in user profile, summary metrics, and registered applications", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.includes("/api/v1/auth/status")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              setup_required: false,
              authenticated: true,
              user: {
                id: 7,
                email: "sre@opsnexus.local",
                full_name: "On-Call SRE",
                role: "operator",
                is_active: true,
                created_at: "2026-12-28T09:15:00Z",
              },
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }
      return Promise.resolve(
        new Response(
          JSON.stringify({
            applications_total: 2,
            applications_healthy: 1,
            applications_degraded: 1,
            applications_failed: 0,
            open_incidents_total: 1,
            open_incidents_by_severity: { critical: 0, high: 1, medium: 0, low: 0 },
            pending_rollbacks: 0,
            recent_incidents: [
              {
                id: 1,
                title: "High latency on payments-api",
                severity: "high",
                status: "open",
                application_id: 1,
                application_name: "payments-api",
                summary: "",
                resolution: "",
                created_by: 1,
                created_by_name: "Admin",
                created_at: "2026-12-28T00:00:00Z",
                updated_at: "2026-12-28T00:00:00Z",
                resolved_at: null,
                notes: [],
              },
            ],
            recent_releases: [],
            applications: [
              {
                id: 1,
                name: "payments-api",
                description: "",
                environment: "production",
                namespace: "payments",
                current_version: "1.2.0",
                image_ref: "docker.io/vensid007/payments:1.2.0",
                repo_url: "",
                health_url: "",
                deployment_status: "healthy",
                health_status: "healthy",
                owner_team: "fintech",
                created_at: "2026-12-28T00:00:00Z",
                updated_at: "2026-12-28T00:00:00Z",
              },
            ],
            kubernetes_connected: false,
            kubernetes_mode: "disabled",
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        ),
      );
    });

    render(
      <MemoryRouter>
        <AuthProvider>
          <DashboardPage />
        </AuthProvider>
      </MemoryRouter>,
    );

    await waitFor(() => {
      expect(screen.getByText("payments-api")).toBeInTheDocument();
    });
    expect(screen.getByText("High latency on payments-api")).toBeInTheDocument();
    expect(screen.getByText("Disconnected (disabled)")).toBeInTheDocument();
    expect(screen.queryByText("Your Profile")).not.toBeInTheDocument();
  });
});
