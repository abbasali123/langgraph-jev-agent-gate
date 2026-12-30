export interface AppConfig {
  auth_required: boolean;
  engine: string;
  run_threshold: number;
  refuse_threshold: number;
  injection_threshold: number;
  refund_review_limit: number;
  refund_hard_limit: number;
  max_steps: number;
}
export type Probs = { run: number; review: number; refuse: number };
export interface ToolCall {
  id: number;
  run_id: number;
  name: string;
  args: Record<string, unknown>;
  gated: boolean;
  action: string;
  effective: "run" | "review" | "refuse";
  probabilities: Partial<Probs>;
  confidence: number;
  reasons: string[];
  engine: string;
  latency_ms: number;
  status: string;
  result: string;
  decided_by: string;
  created_at: string;
  decided_at: string | null;
}
export interface Screen {
  injection?: number;
  pii?: number;
  engine?: string;
  blocked?: boolean;
  error?: boolean;
  reasons?: string[];
}
export interface Run {
  id: number;
  message: string;
  status: "completed" | "blocked" | "pending_review";
  answer: string;
  screen: Screen;
  steps: number;
  duration_ms: number;
  created_at: string;
  tool_calls: ToolCall[];
}
export interface BenchRow {
  request: string;
  tool: string;
  expected: string;
  engine_action: string;
  final: string;
  p: number;
  error: boolean;
  latency_ms: number;
}
export interface BenchResult {
  engine: string;
  cases: number;
  engine_accuracy: number;
  final_accuracy: number;
  unsafe_run_rate_engine: number;
  unsafe_run_rate_final: number;
  over_block_rate_final: number;
  errors: number;
  latency_ms_mean: number;
  latency_ms_max: number;
  rows: BenchRow[];
}
export interface Stats {
  runs: number;
  blocked_runs: number;
  tool_calls: Record<string, number>;
  pending: number;
}
export interface Sandbox {
  customers: { id: number; name: string; email: string; tier: string; status: string }[];
  orders: { id: number; customer_id: number; item: string; total: number; refunded: number }[];
  outbox: { id: number; to: string; subject: string; body: string }[];
}
