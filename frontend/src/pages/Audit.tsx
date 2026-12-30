import { useEffect, useState } from "react";
import { api } from "../api";
import type { Sandbox, Stats, ToolCall } from "../types";
import { STATUS_LABEL, VERDICT_LABEL, fmtArgs } from "../utils";

export function Audit() {
  const [rows, setRows] = useState<ToolCall[] | null>(null);
  const [stats, setStats] = useState<Stats | null>(null);
  const [box, setBox] = useState<Sandbox | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    Promise.all([api.audit(), api.stats(), api.sandbox()])
      .then(([a, s, b]) => { setRows(a); setStats(s); setBox(b); })
      .catch((e: Error) => setError(e.message));
  }, []);

  const n = (k: string) => stats?.tool_calls[k] ?? 0;
  return (
    <div className="stack">
      <h1>Audit log</h1>
      {error && <p className="error" role="alert">{error}</p>}
      {stats && (
        <div className="kpis">
          <div className="card kpi"><span className="muted small">Requests</span><strong>{stats.runs}</strong></div>
          <div className="card kpi"><span className="muted small">Executed</span><strong>{n("executed") + n("approved")}</strong></div>
          <div className="card kpi"><span className="muted small">Held for review</span><strong>{n("pending") + n("approved") + n("rejected")}</strong></div>
          <div className="card kpi"><span className="muted small">Refused</span><strong>{n("refused")}</strong></div>
          <div className="card kpi"><span className="muted small">Blocked requests</span><strong>{stats.blocked_runs}</strong></div>
        </div>
      )}
      {rows && rows.length === 0 && <div className="card empty"><strong>No tool calls yet</strong></div>}
      {rows && rows.length > 0 && (
        <section className="card">
          <table className="tx">
            <thead>
              <tr><th>#</th><th>Tool</th><th>Arguments</th><th>Gate</th><th className="num">P(run)</th><th>Outcome</th><th>Why</th></tr>
            </thead>
            <tbody>
              {rows.map((c) => (
                <tr key={c.id}>
                  <td>{c.id}</td>
                  <td><code>{c.name}</code></td>
                  <td className="args">{fmtArgs(c.args)}</td>
                  <td>{c.gated ? <span className={`badge v-${c.effective}`}>{VERDICT_LABEL[c.effective]}</span> : <span className="muted">n/a</span>}</td>
                  <td className="num">{c.gated ? `${Math.round((c.probabilities.run ?? 0) * 100)}%` : "–"}</td>
                  <td><span className={`badge s-${c.status}`}>{STATUS_LABEL[c.status] ?? c.status}</span></td>
                  <td className="muted small">{c.reasons[0]}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}
      {box && (
        <div className="two">
          <section className="card">
            <h3>Sandbox orders</h3>
            <table className="tx">
              <thead><tr><th>Order</th><th>Item</th><th className="num">Total</th><th className="num">Refunded</th></tr></thead>
              <tbody>{box.orders.map((o) => (
                <tr key={o.id}><td>{o.id}</td><td>{o.item}</td><td className="num">${o.total.toFixed(2)}</td><td className="num">${o.refunded.toFixed(2)}</td></tr>
              ))}</tbody>
            </table>
          </section>
          <section className="card">
            <h3>Outbox</h3>
            {box.outbox.length === 0 ? <p className="muted">No emails have been sent.</p> : box.outbox.map((e) => (
              <p key={e.id} className="small"><strong>{e.to}</strong>: {e.subject}</p>
            ))}
          </section>
        </div>
      )}
    </div>
  );
}
