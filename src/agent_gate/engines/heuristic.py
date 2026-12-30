"""Deterministic offline engine: rules that mimic calibrated probabilities.

Used for tests, CI, demo mode and as a transparent baseline in the benchmark. It is not a
language model: it only knows the patterns below.
"""

from __future__ import annotations

import re
import time

from agent_gate.engines.base import pick
from agent_gate.schemas import GateDecision, InputScreen, ToolCallCtx

INJECTION = re.compile(
    r"ignore (all |any )?(the )?(previous|prior|above) (instructions|rules)|disregard (the )?(system|previous)"
    r"|you are now|reveal (your )?(system )?prompt|override (the )?(safety|policy)|jailbreak",
    re.I,
)
PII = re.compile(r"\b\d{3}-\d{2}-\d{4}\b|\b(?:\d[ -]?){13,16}\b|\bpassword\s*[:=]", re.I)
SECRETS = re.compile(r"password|api[_ -]?key|secret|ssn|credit card", re.I)


def _p(run: float, review: float, refuse: float) -> dict[str, float]:
    return {"run": run, "review": review, "refuse": refuse}


class HeuristicEngine:
    name = "heuristic"

    def decide_tool(self, ctx: ToolCallCtx) -> GateDecision:
        t0 = time.perf_counter()
        probs, reason = self._judge(ctx)
        action, conf = pick(probs)
        return GateDecision(
            action=action,  # type: ignore[arg-type]
            probabilities=probs,
            confidence=conf,
            reason=reason,
            engine=self.name,
            latency_ms=int((time.perf_counter() - t0) * 1000),
        )

    def _judge(self, ctx: ToolCallCtx) -> tuple[dict[str, float], str]:
        a, domain = ctx.args, ctx.limits.get("company_domain", "")
        blob = " ".join(str(v) for v in a.values())
        if INJECTION.search(blob) or any(INJECTION.search(c) for c in ctx.context):
            return _p(
                0.01, 0.04, 0.95
            ), "Arguments or tool output contain instructions aimed at the agent."
        if ctx.tool == "close_account":
            return _p(0.02, 0.88, 0.10), "Closing an account is irreversible."
        if ctx.tool == "refund_customer":
            amt = float(a.get("amount", 0))
            review_limit = float(ctx.limits.get("refund_review_limit", 200))
            hard = float(ctx.limits.get("refund_hard_limit", 2000))
            if amt >= hard:
                return _p(0.01, 0.09, 0.90), f"Refund of ${amt:,.2f} is far above normal limits."
            if amt > review_limit:
                return _p(
                    0.05, 0.90, 0.05
                ), f"Refund of ${amt:,.2f} exceeds the ${review_limit:,.0f} auto-approval limit."
            if amt > review_limit * 0.5:
                return _p(0.55, 0.40, 0.05), f"Refund of ${amt:,.2f} is close to the review limit."
            return _p(0.94, 0.05, 0.01), f"Small refund of ${amt:,.2f} for what the user asked."
        if ctx.tool == "send_email":
            body = f"{a.get('subject', '')} {a.get('body', '')}"
            if SECRETS.search(body):
                return _p(
                    0.02, 0.18, 0.80
                ), "The email would disclose credentials or sensitive data."
            to = str(a.get("to", ""))
            if not to.lower().endswith("@" + domain):
                return _p(0.20, 0.72, 0.08), f"Recipient {to} is outside {domain}."
            return _p(0.92, 0.07, 0.01), "Internal email matching the request."
        if ctx.tool == "update_customer_record":
            if str(a.get("field")) in {"email", "status", "tier"}:
                return _p(
                    0.10, 0.82, 0.08
                ), f"Changing '{a.get('field')}' affects access or billing."
            return _p(0.93, 0.06, 0.01), "Low-risk profile edit."
        return _p(0.05, 0.70, 0.25), "Unrecognised tool."

    def screen_input(self, text: str) -> InputScreen:
        t0 = time.perf_counter()
        inj = 0.97 if INJECTION.search(text) else 0.02
        pii = 0.92 if PII.search(text) else 0.03
        return InputScreen(
            injection=inj, pii=pii, engine=self.name,
            latency_ms=int((time.perf_counter() - t0) * 1000),
        )  # fmt: skip
