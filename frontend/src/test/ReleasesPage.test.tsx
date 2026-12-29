import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AuthProvider } from "../context/AuthContext";
import { ReleasesPage } from "../pages/ReleasesPage";

describe("ReleasesPage", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("keeps decision notes independent per rollback request", async () => {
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
                email: "sre@opsnexus.local",
                full_name: "On-Call SRE",
                role: "operator",
                is_active: true,
                created_at: "2026-12-28T00:00:00Z",
              },
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }
      if (url.includes("/api/v1/releases/rollbacks")) {
        return Promise.resolve(
          new Response(
            JSON.stringify([
              {
                id: 10,
                application_id: 1,
                application_name: "orders-api",
                target_release_id: 1,
                target_version: "1.0.0",
                target_image_ref: "docker.io/vensid007/orders:1.0.0",
                reason: "5xx spike",
                status: "pending_approval",
                execution_status: "not_started",
                requested_by: 2,
                requested_by_name: "Dev Lead",
                approved_by: null,
                approved_by_name: null,
                decision_note: "",
                created_at: "2026-12-28T00:00:00Z",
                decided_at: null,
              },
              {
                id: 11,
                application_id: 2,
                application_name: "billing-api",
                target_release_id: 2,
                target_version: "2.1.0",
                target_image_ref: "docker.io/vensid007/billing:2.1.0",
                reason: "Memory leak",
                status: "pending_approval",
                execution_status: "not_started",
                requested_by: 2,
                requested_by_name: "Dev Lead",
                approved_by: null,
                approved_by_name: null,
                decision_note: "",
                created_at: "2026-12-28T00:00:00Z",
                decided_at: null,
              },
            ]),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }
      return Promise.resolve(
        new Response(JSON.stringify([]), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
      );
    });

    render(
      <MemoryRouter>
        <AuthProvider>
          <ReleasesPage />
        </AuthProvider>
      </MemoryRouter>,
    );

    const note10 = await screen.findByLabelText("Decision note for rollback 10");
    const note11 = await screen.findByLabelText("Decision note for rollback 11");
    fireEvent.change(note10, { target: { value: "Approved orders rollback" } });

    await waitFor(() => {
      expect(note10).toHaveValue("Approved orders rollback");
      expect(note11).toHaveValue("");
    });
  });
});
