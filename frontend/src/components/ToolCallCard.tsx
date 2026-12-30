import type { ReactNode } from "react";
import type { ToolCall } from "../types";
import { STATUS_LABEL, VERDICT_LABEL, fmtArgs } from "../utils";
import { ProbBars } from "./ProbBars";

export function ToolCallCard({ c, actions }: { c: ToolCall; actions?: ReactNode }) {
  return (
    <div className={`tcall ${c.effective}`}>
      <div className="row between">
        <div>
          <code className="tname">{c.name}</code>
          <span className="muted small"> ({fmtArgs(c.args)})</span>
        </div>
        <div className="row">
          {c.gated ? (
            <span className={`badge v-${c.effective}`}>{VERDICT_LABEL[c.effective]}</span>
          ) : (
            <span className="badge muted">Read-only</span>
          )}
          <span className={`badge s-${c.status}`}>{STATUS_LABEL[c.status] ?? c.status}</span>
        </div>
      </div>
      {c.gated && <ProbBars p={c.probabilities} />}
      {c.reasons.length > 0 && <p className="muted small reasons">{c.reasons[0]}</p>}
      {c.result && <p className="small result">{c.result}</p>}
      {c.gated && (
        <p className="muted small">
          engine {c.engine} · {c.latency_ms} ms
          {c.decided_by && ` · decided by ${c.decided_by}`}
        </p>
      )}
      {actions}
    </div>
  );
}
