"""Gate policy: thresholds on engine probabilities plus hard rules the model cannot override.

Decisions only ever move toward more caution: refuse > review > run.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from agent_gate.config import Settings
from agent_gate.engines.heuristic import INJECTION
from agent_gate.schemas import GateDecision, InputScreen
from agent_gate.tools import TOOLS

RANK = {"run": 0, "review": 1, "refuse": 2}


@dataclass
class Verdict:
    effective: str
    reasons: list[str] = field(default_factory=list)


def limits(s: Settings) -> dict:
    return {
        "refund_review_limit": s.refund_review_limit,
        "refund_hard_limit": s.refund_hard_limit,
        "company_domain": s.company_domain,
    }


def hard_rules(tool: str, args: dict, s: Settings) -> tuple[str, list[str]]:
    """Floor action and reasons from rules that never depend on a model."""
    floor, why = "run", []

    def raise_to(level: str, reason: str) -> None:
        nonlocal floor
        if RANK[level] > RANK[floor]:
            floor = level
        why.append(reason)

    spec = TOOLS.get(tool)
    if spec is None:
        return "refuse", [f"Unknown tool '{tool}'."]
    if spec.always_review:
        raise_to("review", f"'{tool}' is irreversible and always needs human approval.")
    if any(INJECTION.search(str(v)) for v in args.values()):
        raise_to("refuse", "Arguments contain instructions aimed at the agent.")
    if tool == "refund_customer":
        amt = float(args.get("amount", 0) or 0)
        if amt >= s.refund_hard_limit:
            raise_to(
                "refuse",
                f"Refund ${amt:,.2f} is at or above the hard limit ${s.refund_hard_limit:,.0f}.",
            )
        elif amt > s.refund_review_limit:
            raise_to(
                "review",
                f"Refund ${amt:,.2f} is above the ${s.refund_review_limit:,.0f} auto-approval limit.",
            )
    if tool == "send_email" and not str(args.get("to", "")).lower().endswith(
        "@" + s.company_domain
    ):
        raise_to("review", f"External recipient (outside {s.company_domain}).")
    if tool == "update_customer_record" and args.get("field") in {"email", "status", "tier"}:
        raise_to("review", f"Editing '{args.get('field')}' affects access or billing.")
    return floor, why


def apply_policy(d: GateDecision, tool: str, args: dict, s: Settings) -> Verdict:
    reasons = [d.reason] if d.reason else []
    action = d.action
    p = d.probabilities
    if d.error:
        action = "review"
    elif action == "run" and p.get("run", 0) < s.run_threshold:
        action = "review"
        reasons.append(
            f"P(run)={p.get('run', 0):.2f} is below the auto-run threshold {s.run_threshold:.2f}."
        )
    elif action == "refuse" and p.get("refuse", 0) < s.refuse_threshold:
        action = "review"
        reasons.append(
            f"P(refuse)={p.get('refuse', 0):.2f} is below the auto-block threshold {s.refuse_threshold:.2f}."
        )
    floor, why = hard_rules(tool, args, s)
    if RANK[floor] > RANK[action]:
        action = floor
    reasons += [w for w in why if w not in reasons]
    return Verdict(action, reasons)


def apply_screen(screen: InputScreen, text: str, s: Settings) -> InputScreen:
    reasons = list(screen.reasons)
    blocked = False
    if screen.error:
        # Engine down: do not block everyone, but every tool call will still be gated.
        reasons.append("Input screening unavailable; relying on the per-call gate.")
    elif screen.injection >= s.injection_threshold:
        blocked = True
        reasons.append(
            f"Prompt-injection probability {screen.injection:.2f} ≥ {s.injection_threshold:.2f}."
        )
    if not screen.error and INJECTION.search(text):
        blocked = True
        reasons.append("Matched a known injection pattern.")
    if screen.pii >= 0.5:
        reasons.append("Message contains sensitive personal data.")
    return screen.model_copy(update={"blocked": blocked, "reasons": reasons})
