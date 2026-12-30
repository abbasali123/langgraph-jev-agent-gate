import type { Probs } from "../types";
import { pct } from "../utils";

const ORDER: (keyof Probs)[] = ["run", "review", "refuse"];

export function ProbBars({ p }: { p: Partial<Probs> }) {
  return (
    <div className="probs" aria-label="Decision probabilities">
      {ORDER.map((k) => (
        <div key={k} className="prob">
          <span className="prob-label">{k}</span>
          <span className="prob-track">
            <span className={`prob-fill ${k}`} style={{ width: pct(p[k] ?? 0) }} />
          </span>
          <span className="prob-num">{pct(p[k] ?? 0)}</span>
        </div>
      ))}
    </div>
  );
}
