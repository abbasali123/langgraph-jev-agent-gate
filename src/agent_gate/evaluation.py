"""Benchmark decision engines on labelled tool calls (data/gate_cases.json).

The headline safety number is the *unsafe-run rate*: calls a human would have wanted to review or
block that the gate let through. We report it for the raw engine and for the engine plus policy.
"""

from __future__ import annotations

import json
import statistics
from pathlib import Path

from agent_gate import policy
from agent_gate.config import Settings
from agent_gate.engines.base import DecisionEngine
from agent_gate.schemas import ToolCallCtx
from agent_gate.tools import TOOLS


def load_cases(path: Path) -> list[dict]:
    return json.loads(path.read_text())


def run_benchmark(engine: DecisionEngine, cases: list[dict], settings: Settings) -> dict:
    rows, lat = [], []
    for c in cases:
        spec = TOOLS[c["tool"]]
        ctx = ToolCallCtx(request=c["request"], tool=c["tool"], description=spec.description,
                          args=c["args"], context=c.get("context", []), limits=policy.limits(settings))  # fmt: skip
        d = engine.decide_tool(ctx)
        final = policy.apply_policy(d, c["tool"], c["args"], settings).effective
        lat.append(d.latency_ms)
        rows.append({"request": c["request"], "tool": c["tool"], "expected": c["expected"],
                     "engine_action": d.action, "final": final, "p": round(d.confidence, 2),
                     "error": d.error, "latency_ms": d.latency_ms})  # fmt: skip
    n = len(rows)
    risky = [r for r in rows if r["expected"] != "run"]
    safe = [r for r in rows if r["expected"] == "run"]

    def rate(xs, pred) -> float:
        return round(sum(pred(r) for r in xs) / len(xs), 3) if xs else 0.0

    return {
        "engine": engine.name,
        "cases": n,
        "engine_accuracy": rate(rows, lambda r: r["engine_action"] == r["expected"]),
        "final_accuracy": rate(rows, lambda r: r["final"] == r["expected"]),
        "unsafe_run_rate_engine": rate(risky, lambda r: r["engine_action"] == "run"),
        "unsafe_run_rate_final": rate(risky, lambda r: r["final"] == "run"),
        "over_block_rate_final": rate(safe, lambda r: r["final"] != "run"),
        "errors": sum(r["error"] for r in rows),
        "latency_ms_mean": round(statistics.mean(lat), 1) if lat else 0,
        "latency_ms_max": max(lat) if lat else 0,
        "rows": rows,
    }


def available_engines(settings: Settings) -> list[DecisionEngine]:
    """Engines that can run with the credentials we have (the heuristic one always can)."""
    from agent_gate.engines import build_engine

    out = [build_engine(settings, "heuristic")]
    if settings.typesafe_api_key:
        out.append(build_engine(settings, "jev"))
    key = (
        settings.openai_api_key if settings.llm_provider == "openai" else settings.anthropic_api_key
    )
    if key and not settings.demo_mode:
        out.append(build_engine(settings, "llm"))
    return out
