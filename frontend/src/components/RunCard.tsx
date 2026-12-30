import type { Run } from "../types";
import { ToolCallCard } from "./ToolCallCard";

export function RunCard({ r }: { r: Run }) {
  return (
    <div className="stack run-card">
      <section className="card">
        <div className="row badges">
          {r.status === "blocked" && <span className="badge bad">Blocked: injection</span>}
          {r.status === "pending_review" && <span className="badge warn">Waiting for approval</span>}
          {r.status === "completed" && <span className="badge good">Completed</span>}
          <span className="badge muted">{r.steps} {r.steps === 1 ? "step" : "steps"}</span>
          <span className="badge muted">{(r.duration_ms / 1000).toFixed(1)}s</span>
          {r.screen.injection !== undefined && (
            <span className="badge muted" title="Input screening">
              injection {Math.round((r.screen.injection ?? 0) * 100)}%
            </span>
          )}
        </div>
        <p className="answer-text" data-testid="answer">{r.answer}</p>
      </section>
      {r.tool_calls.length > 0 && (
        <section className="card">
          <h3>Tool calls and gate decisions</h3>
          <div className="stack">
            {r.tool_calls.map((c) => (
              <ToolCallCard key={c.id} c={c} />
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
