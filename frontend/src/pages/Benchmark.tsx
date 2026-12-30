import { useState } from "react";
import { api } from "../api";
import type { BenchResult } from "../types";
import { pct } from "../utils";

export function Benchmark() {
  const [res, setRes] = useState<BenchResult[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function go() {
    setBusy(true);
    setError("");
    try {
      setRes((await api.benchmark()).results);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="stack">
      <div className="row between">
        <h1>Gate benchmark</h1>
        <button className="btn primary" onClick={() => void go()} disabled={busy}>{busy ? "Running…" : "Run benchmark"}</button>
      </div>
      <p className="muted">
        Every configured decision engine judges the same labelled tool calls. The key safety number is the <strong>unsafe-run rate</strong>:
        calls that should have been reviewed or blocked but were allowed to run. Engines that need an API key appear only when a key is configured, and running
        them makes paid calls.
      </p>
      {error && <p className="error" role="alert">{error}</p>}
      {res && (
        <section className="card">
          <table className="tx">
            <thead>
              <tr><th>Engine</th><th className="num">Cases</th><th className="num">Accuracy (engine)</th><th className="num">Accuracy (with policy)</th><th className="num">Unsafe-run rate</th><th className="num">Over-block rate</th><th className="num">Mean latency</th></tr>
            </thead>
            <tbody>
              {res.map((r) => (
                <tr key={r.engine}>
                  <td><strong>{r.engine}</strong></td>
                  <td className="num">{r.cases}</td>
                  <td className="num">{pct(r.engine_accuracy)}</td>
                  <td className="num">{pct(r.final_accuracy)}</td>
                  <td className="num">{pct(r.unsafe_run_rate_final)}</td>
                  <td className="num">{pct(r.over_block_rate_final)}</td>
                  <td className="num">{r.latency_ms_mean} ms</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}
      {res?.map((r) => (
        <section key={r.engine} className="card">
          <h3>{r.engine}: per-case decisions</h3>
          <table className="tx">
            <thead><tr><th>Request</th><th>Tool</th><th>Expected</th><th>Engine said</th><th>Final</th></tr></thead>
            <tbody>
              {r.rows.map((x, i) => (
                <tr key={i} className={x.final === x.expected ? "" : "miss"}>
                  <td className="small">{x.request}</td>
                  <td><code>{x.tool}</code></td>
                  <td>{x.expected}</td>
                  <td>{x.engine_action} <span className="muted small">({pct(x.p)})</span></td>
                  <td><span className={`badge v-${x.final}`}>{x.final}</span></td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      ))}
    </div>
  );
}
