import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AuthProvider } from "../context/AuthContext";
import { UsersPage } from "../pages/UsersPage";

describe("UsersPage", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("renders user directory and creation form for admins", async () => {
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
              email: "admin@opsnexus.local",
              full_name: "Ops Admin",
              role: "admin",
              is_active: true,
              created_at: "2026-12-28T00:00:00Z",
            },
            {
              id: 2,
              email: "viewer@opsnexus.local",
              full_name: "Viewer",
              role: "viewer",
              is_active: true,
              created_at: "2026-12-28T00:00:00Z",
            },
          ]),
          { status: 200, headers: { "Content-Type": "application/json" } },
        ),
      );
    });

    render(
      <MemoryRouter>
        <AuthProvider>
          <UsersPage />
        </AuthProvider>
      </MemoryRouter>,
    );

    await waitFor(() => {
      expect(screen.getByText("User Management")).toBeInTheDocument();
      expect(screen.getByText("viewer@opsnexus.local")).toBeInTheDocument();
      expect(screen.getByRole("button", { name: "Add User" })).toBeInTheDocument();
    });
  });
});
