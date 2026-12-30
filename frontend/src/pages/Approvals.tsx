import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import { ToolCallCard } from "../components/ToolCallCard";
import type { ToolCall } from "../types";

export function Approvals({ onChange }: { onChange?: () => void }) {
  const [items, setItems] = useState<ToolCall[] | null>(null);
  const [error, setError] = useState("");

  const load = useCallback(() => {
    api.approvals().then(setItems).catch((e: Error) => setError(e.message));
  }, []);
  useEffect(load, [load]);

  async function decide(id: number, ok: boolean) {
    setError("");
    try {
      await (ok ? api.approve(id) : api.reject(id));
      load();
      onChange?.();
    } catch (e) {
      setError((e as Error).message);
    }
  }

  return (
    <div className="stack">
      <h1>Approval queue</h1>
      <p className="muted">Calls the gate was not sure about, or that policy says a person must confirm. Nothing here has run yet.</p>
      {error && <p className="error" role="alert">{error}</p>}
      {items && items.length === 0 && (
        <div className="card empty">
          <strong>Nothing waiting</strong>
          <span className="muted">Risky or uncertain tool calls will show up here.</span>
        </div>
      )}
      {items?.map((c) => (
        <ToolCallCard
          key={c.id}
          c={c}
          actions={
            <div className="row actions-row">
              <button className="btn primary small" onClick={() => void decide(c.id, true)}>Approve and run</button>
              <button className="btn danger small" onClick={() => void decide(c.id, false)}>Reject</button>
            </div>
          }
        />
      ))}
    </div>
  );
}
