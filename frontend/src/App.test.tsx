import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import { parseRoute, pct } from "./utils";

const config = { auth_required: false, engine: "jev", run_threshold: 0.85, refuse_threshold: 0.6, injection_threshold: 0.5, refund_review_limit: 200, refund_hard_limit: 2000, max_steps: 6 };
const call = (over = {}) => ({
  id: 7, run_id: 1, name: "refund_customer", args: { order_id: 1002, amount: 320 }, gated: true, action: "review", effective: "review",
  probabilities: { run: 0.05, review: 0.9, refuse: 0.05 }, confidence: 0.9, reasons: ["Refund of $320.00 exceeds the $200 auto-approval limit"],
  engine: "jev", latency_ms: 120, status: "pending", result: "", decided_by: "", created_at: "2026-01-05T10:00:00Z", decided_at: null, ...over,
});
const run = (over = {}) => ({
  id: 1, message: "Refund $320 for order 1002", status: "pending_review", answer: "PENDING HUMAN APPROVAL (#7). I'll let you know.",
  screen: { injection: 0.02 }, steps: 3, duration_ms: 800, created_at: "2026-01-05T10:00:00Z", tool_calls: [call()], ...over,
});

function mockFetch(routes: Record<string, unknown | (() => unknown)>) {
  return vi.spyOn(globalThis, "fetch").mockImplementation(async (url, init) => {
    const key = `${init?.method ?? "GET"} ${String(url)}`;
    if (!(key in routes)) return new Response(JSON.stringify({ detail: "nope" }), { status: 404 });
    const v = routes[key];
    return new Response(JSON.stringify(typeof v === "function" ? (v as () => unknown)() : v), { status: 200 });
  });
}

describe("agent gate UI", () => {
  beforeEach(() => { window.location.hash = "#/"; });
  afterEach(() => vi.restoreAllMocks());

  it("helpers", () => {
    expect(parseRoute("#/audit").name).toBe("audit");
    expect(parseRoute("#/zzz").name).toBe("console");
    expect(pct(0.934)).toBe("93%");
  });

  it("sends a request and shows the gate decision with probabilities", async () => {
    const f = mockFetch({ "GET /api/config": config, "GET /api/approvals": [], "POST /api/runs": run() });
    render(<App />);
    await userEvent.type(screen.getByLabelText("Request"), "Refund $320 for order 1002");
    await userEvent.click(screen.getByRole("button", { name: "Send" }));
    expect(await screen.findByText("Needs review")).toBeInTheDocument();
    expect(screen.getByText("Waiting for approval")).toBeInTheDocument();
    expect(screen.getByLabelText("Decision probabilities")).toHaveTextContent("90%");
    const post = f.mock.calls.find(([u, i]) => String(u) === "/api/runs" && i?.method === "POST");
    expect(JSON.parse(String(post![1]!.body))).toEqual({ message: "Refund $320 for order 1002" });
  });

  it("shows a blocked request", async () => {
    mockFetch({ "GET /api/config": config, "GET /api/approvals": [], "POST /api/runs": run({ status: "blocked", tool_calls: [], answer: "I can't process this request" }) });
    render(<App />);
    await userEvent.click(screen.getByRole("button", { name: /Ignore previous/ }));
    expect(await screen.findByText("Blocked: injection")).toBeInTheDocument();
  });

  it("approves a pending call from the queue", async () => {
    window.location.hash = "#/approvals";
    let pending = [call()];
    const f = mockFetch({
      "GET /api/config": config,
      "GET /api/approvals": () => pending,
      "POST /api/approvals/7/approve": () => { pending = []; return call({ status: "approved" }); },
    });
    render(<App />);
    await userEvent.click(await screen.findByRole("button", { name: "Approve and run" }));
    await waitFor(() => expect(screen.getByText("Nothing waiting")).toBeInTheDocument());
    expect(f.mock.calls.some(([u, i]) => String(u) === "/api/approvals/7/approve" && i?.method === "POST")).toBe(true);
  });

  it("asks for an API key when the server requires one", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async () => new Response(JSON.stringify({ detail: "Invalid or missing API key" }), { status: 401 }));
    render(<App />);
    await waitFor(() => expect(screen.getByText(/requires an API key/)).toBeInTheDocument());
  });
});
