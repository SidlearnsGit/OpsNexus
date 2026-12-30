import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AuthProvider } from "../context/AuthContext";
import { ObservabilityPage } from "../pages/ObservabilityPage";

describe("ObservabilityPage", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("renders built-in live metrics, latency histogram, and firing alerts", async () => {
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
                created_at: "2026-12-30T00:00:00Z",
              },
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }
      return Promise.resolve(
        new Response(
          JSON.stringify({
            source: "builtin_registry",
            metrics: {
              requests_total: 42,
              errors_5xx_total: 1,
              error_rate_pct: 2.38,
              latency_p50_ms: 12.5,
              latency_p95_ms: 48.2,
              latency_p99_ms: 90.0,
              latency_buckets: [
                { label: "10ms", count: 20, cumulative: 20 },
                { label: "50ms", count: 18, cumulative: 38 },
              ],
              top_endpoints: [{ method: "GET", path: "/health/live", count: 22, errors_5xx: 0 }],
              applications_by_status: { healthy: 2 },
              open_incidents_by_severity: { critical: 0 },
              pending_rollbacks: 0,
              database_ready: true,
              database_schema_version: 3,
              kubernetes_connected: false,
              process_memory_mb: 64.2,
              process_cpu_seconds: 1.5,
            },
            alerts: {
              source: "builtin_evaluator",
              firing_count: 1,
              rules: [
                {
                  name: "OpsNexusKubernetesDisconnected",
                  severity: "warning",
                  status: "firing",
                  value: "disconnected",
                  threshold: "kubernetes_connected == 1",
                  description: "Read-only Kubernetes API connectivity.",
                  runbook: "docs/TROUBLESHOOTING.md",
                },
              ],
            },
            integrations: {
              prometheus: {
                configured: false,
                status: "unconfigured",
                url: "",
                message: "Set OPSNEXUS_PROMETHEUS_URL",
                alerts: [],
              },
              alertmanager: {
                configured: false,
                status: "unconfigured",
                url: "",
                message: "Set OPSNEXUS_ALERTMANAGER_URL",
                alerts: [],
              },
              grafana: {
                configured: false,
                status: "unconfigured",
                url: "",
                dashboard_url: "",
                message: "Set OPSNEXUS_GRAFANA_URL",
              },
            },
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        ),
      );
    });

    render(
      <MemoryRouter>
        <AuthProvider>
          <ObservabilityPage />
        </AuthProvider>
      </MemoryRouter>,
    );

    await waitFor(() => {
      expect(screen.getByText("42")).toBeInTheDocument();
      expect(screen.getByText("48.2 ms")).toBeInTheDocument();
      expect(screen.getByText("Request Latency Distribution (Histogram)")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: /Alerts \(1 firing\)/i }));
    expect(screen.getByText("OpsNexusKubernetesDisconnected")).toBeInTheDocument();
  });
});
