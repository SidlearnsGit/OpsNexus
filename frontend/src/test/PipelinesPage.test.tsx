import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AuthProvider } from "../context/AuthContext";
import { PipelinesPage } from "../pages/PipelinesPage";

describe("PipelinesPage", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("shows live GitHub Actions workflow runs distinctly", async () => {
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
                full_name: "Admin",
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
            source: "github_live",
            configured: true,
            repo: "SidlearnsGit/OpsNexus",
            total_count: 1,
            message: "Live data",
            items: [
              {
                id: 501,
                name: "CI",
                head_branch: "enhancement/opsnexus-v2",
                head_sha: "abcdef123456",
                status: "completed",
                conclusion: "success",
                event: "push",
                html_url: "https://github.com/SidlearnsGit/OpsNexus/actions/runs/501",
                created_at: "2026-12-29T10:00:00Z",
                updated_at: "2026-12-29T10:01:30Z",
                duration_seconds: 90,
              },
            ],
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        ),
      );
    });

    render(
      <MemoryRouter>
        <AuthProvider>
          <PipelinesPage />
        </AuthProvider>
      </MemoryRouter>,
    );

    await waitFor(() => {
      expect(screen.getByText(/Live GitHub data/i)).toBeInTheDocument();
      expect(screen.getByText("Date & Time")).toBeInTheDocument();
      expect(screen.getByText("1m 30s")).toBeInTheDocument();
      expect(screen.getByText("abcdef1")).toBeInTheDocument();
    });
  });

  it("shows honest unavailable banner when GitHub API fails", async () => {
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
                email: "viewer@opsnexus.local",
                full_name: "Viewer",
                role: "viewer",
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
            source: "unavailable",
            configured: false,
            repo: "SidlearnsGit/OpsNexus",
            total_count: 0,
            message: "GitHub API rate limit exceeded.",
            items: [],
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        ),
      );
    });

    render(
      <MemoryRouter>
        <AuthProvider>
          <PipelinesPage />
        </AuthProvider>
      </MemoryRouter>,
    );

    await waitFor(() => {
      expect(screen.getByText(/No simulated runs are displayed/i)).toBeInTheDocument();
    });
  });
});
