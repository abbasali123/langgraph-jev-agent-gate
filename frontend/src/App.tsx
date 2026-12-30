import { useCallback, useEffect, useState } from "react";
import { api, getApiKey, setApiKey } from "./api";
import { usePolling } from "./hooks/usePolling";
import { Approvals } from "./pages/Approvals";
import { Audit } from "./pages/Audit";
import { Benchmark } from "./pages/Benchmark";
import { Console } from "./pages/Console";
import type { AppConfig } from "./types";
import { parseRoute } from "./utils";

const NAV: [string, string, string][] = [
  ["console", "#/", "Console"],
  ["approvals", "#/approvals", "Approvals"],
  ["audit", "#/audit", "Audit log"],
  ["benchmark", "#/benchmark", "Benchmark"],
];

export default function App() {
  const [route, setRoute] = useState(() => parseRoute(window.location.hash));
  const [config, setConfig] = useState<AppConfig | null>(null);
  const [needsKey, setNeedsKey] = useState(false);
  const [key, setKey] = useState(getApiKey());

  useEffect(() => {
    const on = () => setRoute(parseRoute(window.location.hash));
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  const load = useCallback(() => {
    api.config().then((c) => { setConfig(c); setNeedsKey(false); }).catch((e: { status?: number }) => setNeedsKey(e.status === 401));
  }, []);
  useEffect(load, [load]);
  const { data: pending, refresh } = usePolling(() => api.approvals(), 8000, [needsKey], !needsKey);

  return (
    <div className="shell">
      <aside className="sidebar">
        <a className="brand" href="#/"><span className="logo">⛨</span> Agent Gate</a>
        <nav aria-label="Main">
          {NAV.map(([name, href, label]) => (
            <a key={name} href={href} className={route.name === name ? "nav active" : "nav"}>
              {label}
              {name === "approvals" && !!pending?.length && <span className="count" title="Waiting for approval">{pending.length}</span>}
            </a>
          ))}
        </nav>
        <details className="settings">
          <summary>Settings</summary>
          <label htmlFor="apikey">API key</label>
          <input id="apikey" type="password" value={key} placeholder={config?.auth_required ? "required" : "optional"} onChange={(e) => setKey(e.target.value)} />
          <button className="btn small" onClick={() => { setApiKey(key); load(); }}>Save</button>
          {config && (
            <p className="muted small">
              Gate engine: {config.engine}. Auto-run needs P(run) ≥ {config.run_threshold}; refunds over ${config.refund_review_limit} need a human.
            </p>
          )}
        </details>
      </aside>
      <main className="main" key={route.name}>
        {needsKey ? <p className="error">This server requires an API key. Enter it under Settings.</p> : (
          route.name === "approvals" ? <Approvals onChange={() => void refresh()} /> :
          route.name === "audit" ? <Audit /> :
          route.name === "benchmark" ? <Benchmark /> : <Console />
        )}
      </main>
    </div>
  );
}
