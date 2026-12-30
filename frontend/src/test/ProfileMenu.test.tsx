import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ProfileMenu } from "../components/ProfileMenu";
import { AuthProvider } from "../context/AuthContext";

describe("ProfileMenu", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("shows profile details on hover and links to /users for password/account changes", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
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

    render(
      <MemoryRouter>
        <AuthProvider>
          <ProfileMenu />
        </AuthProvider>
      </MemoryRouter>,
    );

    const trigger = await screen.findByRole("button", { name: "Open profile details" });
    expect(screen.queryByText("sre@opsnexus.local")).not.toBeInTheDocument();

    fireEvent.mouseEnter(trigger.parentElement!);
    await waitFor(() => {
      expect(screen.getByText("On-Call SRE")).toBeInTheDocument();
      expect(screen.getByText("sre@opsnexus.local")).toBeInTheDocument();
      expect(screen.getByText("#7")).toBeInTheDocument();
      expect(screen.getByRole("link", { name: /Change Password & Settings/i })).toHaveAttribute(
        "href",
        "/users",
      );
    });
  });
});
