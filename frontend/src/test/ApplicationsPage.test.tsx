import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AuthProvider } from "../context/AuthContext";
import { ApplicationsPage } from "../pages/ApplicationsPage";

describe("ApplicationsPage", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("lists registered applications and allows operators to open the register form", async () => {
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
              name: "opsnexus-api",
              description: "Core backend service",
              environment: "staging",
              namespace: "opsnexus",
              current_version: "0.1.0",
              image_ref: "docker.io/vensid007/opsnexus-backend:0.1.0",
              repo_url: "",
              health_url: "",
              deployment_status: "healthy",
              health_status: "healthy",
              owner_team: "platform",
              created_at: "2026-12-28T00:00:00Z",
              updated_at: "2026-12-28T00:00:00Z",
            },
          ]),
          { status: 200, headers: { "Content-Type": "application/json" } },
        ),
      );
    });

    render(
      <MemoryRouter>
        <AuthProvider>
          <ApplicationsPage />
        </AuthProvider>
      </MemoryRouter>,
    );

    await waitFor(() => {
      expect(screen.getByText("opsnexus-api")).toBeInTheDocument();
    });
    expect(screen.getByText("Register Application")).toBeInTheDocument();
  });
});
