export type Route = { name: "console" | "approvals" | "audit" | "benchmark" };
export function parseRoute(hash: string): Route {
  const n = hash.replace(/^#\/?/, "");
  return { name: (["approvals", "audit", "benchmark"].includes(n) ? n : "console") as Route["name"] };
}
export const pct = (x: number): string => `${Math.round(x * 100)}%`;
export const fmtArgs = (a: Record<string, unknown>): string =>
  Object.entries(a)
    .map(([k, v]) => `${k}=${typeof v === "string" ? JSON.stringify(v) : String(v)}`)
    .join(", ");
export const VERDICT_LABEL: Record<string, string> = { run: "Auto-run", review: "Needs review", refuse: "Blocked" };
export const STATUS_LABEL: Record<string, string> = {
  executed: "Executed",
  refused: "Refused",
  pending: "Awaiting approval",
  approved: "Approved",
  rejected: "Rejected",
  failed: "Failed",
};
