"""The decision-engine interface the gate depends on."""

from __future__ import annotations

from typing import Protocol

from agent_gate.schemas import ACTIONS, GateDecision, InputScreen, ToolCallCtx


class DecisionEngine(Protocol):
    name: str

    def decide_tool(self, ctx: ToolCallCtx) -> GateDecision: ...
    def screen_input(self, text: str) -> InputScreen: ...


def normalise(probs: dict[str, float]) -> dict[str, float]:
    """Keep exactly run/review/refuse, clamp to >= 0 and renormalise to sum 1."""
    p = {a: max(0.0, float(probs.get(a, 0.0))) for a in ACTIONS}
    total = sum(p.values())
    if total <= 0:
        return {"run": 0.0, "review": 1.0, "refuse": 0.0}
    return {a: round(v / total, 4) for a, v in p.items()}


def fail_closed(engine: str, why: str, latency_ms: int = 0) -> GateDecision:
    """When the engine is down we never auto-run: send the call to a human."""
    return GateDecision(
        action="review",
        probabilities={"run": 0.0, "review": 1.0, "refuse": 0.0},
        confidence=1.0,
        reason=f"Gate engine unavailable ({why}); escalated to a human.",
        engine=engine,
        latency_ms=latency_ms,
        error=True,
    )


def pick(probs: dict[str, float]) -> tuple[str, float]:
    action = max(ACTIONS, key=lambda a: probs[a])
    return action, probs[action]
