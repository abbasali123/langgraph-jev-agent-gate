import type { AppConfig, BenchResult, Run, Sandbox, Stats, ToolCall } from "./types";

const KEY = "gate.apiKey";
export const getApiKey = (): string => localStorage.getItem(KEY) ?? "";
export const setApiKey = (v: string): void => {
  if (v) localStorage.setItem(KEY, v);
  else localStorage.removeItem(KEY);
};

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  const key = getApiKey();
  if (key) headers["X-API-Key"] = key;
  const res = await fetch(`/api${path}`, { ...init, headers: { ...headers, ...init.headers } });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
    } catch {
      /* keep statusText */
    }
    throw new ApiError(res.status, detail);
  }
  return (await res.json()) as T;
}
const post = <T>(path: string, body?: unknown) =>
  request<T>(path, { method: "POST", body: body === undefined ? undefined : JSON.stringify(body) });

export const api = {
  config: () => request<AppConfig>("/config"),
  run: (message: string) => post<Run>("/runs", { message }),
  runs: () => request<Run[]>("/runs"),
  approvals: () => request<ToolCall[]>("/approvals"),
  approve: (id: number) => post<ToolCall>(`/approvals/${id}/approve`),
  reject: (id: number) => post<ToolCall>(`/approvals/${id}/reject`, {}),
  audit: () => request<ToolCall[]>("/audit"),
  stats: () => request<Stats>("/stats"),
  sandbox: () => request<Sandbox>("/sandbox"),
  benchmark: () => post<{ results: BenchResult[] }>("/benchmark"),
};
