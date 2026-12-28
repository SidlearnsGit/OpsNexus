const VARIANT_MAP: Record<string, string> = {
  healthy: "badge-ok",
  deployed: "badge-ok",
  resolved: "badge-ok",
  executed: "badge-ok",
  approved: "badge-ok",
  running: "badge-ok",
  low: "badge-neutral",
  unknown: "badge-neutral",
  pending: "badge-warn",
  pending_approval: "badge-warn",
  degraded: "badge-warn",
  medium: "badge-warn",
  investigating: "badge-warn",
  deploying: "badge-info",
  rolling_out: "badge-info",
  mitigated: "badge-info",
  rolled_back: "badge-info",
  high: "badge-err",
  critical: "badge-err",
  failed: "badge-err",
  down: "badge-err",
  open: "badge-err",
  rejected: "badge-err",
};

export function StatusBadge({ value }: { value: string }) {
  const key = value.toLowerCase();
  const variant = VARIANT_MAP[key] ?? "badge-neutral";
  return <span className={`badge ${variant}`}>{value.replace(/_/g, " ")}</span>;
}
