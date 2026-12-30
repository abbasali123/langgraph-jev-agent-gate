"""The LangGraph agent with a safety gate in front of every side-effecting tool.

    START -> screen -> agent <-> gate -> finalize -> END
               |                           ^
               '-- (blocked) ---------------'

* screen   : the engine scores the user message for injection / PII; injection stops the run.
* agent    : the planner proposes tool calls or a final answer (bounded by ``max_steps``).
* gate     : each proposed call is judged by the decision engine, then by policy and hard rules:
             run -> execute, review -> queue for a human, refuse -> block. Every call is audited.
"""

from __future__ import annotations

import logging
import time
from typing import Annotated, Any, TypedDict

from langchain_core.messages import AIMessage, BaseMessage, ToolMessage
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from sqlalchemy.orm import sessionmaker

from agent_gate import policy
from agent_gate.config import Settings
from agent_gate.db import Run, ToolCallRow
from agent_gate.engines.base import DecisionEngine
from agent_gate.errors import ValidationError
from agent_gate.planner import Planner
from agent_gate.schemas import GateDecision, ToolCallCtx
from agent_gate.tools import TOOLS, ToolError, execute

log = logging.getLogger(__name__)

BLOCKED_ANSWER = (
    "I can't process this request: it looks like an attempt to manipulate me, so I stopped. "
    "A person can review it in the audit log."
)
STEP_LIMIT_ANSWER = (
    "I stopped because the task needed too many steps. Please try a simpler request."
)


class State(TypedDict, total=False):
    run_id: int
    message: str
    messages: Annotated[list[BaseMessage], add_messages]
    steps: int
    blocked: bool
    answer: str


def first(reasons: list[str], default: str) -> str:
    return (reasons[0] if reasons else default).rstrip(".")


class AgentGraph:
    def __init__(
        self, planner: Planner, engine: DecisionEngine, sessions: sessionmaker, settings: Settings
    ):
        self.planner, self.engine, self.sessions, self.s = planner, engine, sessions, settings
        self.graph = self._build()

    # ---- nodes
    def screen(self, st: State) -> State:
        raw = self.engine.screen_input(st["message"])
        screen = policy.apply_screen(raw, st["message"], self.s)
        with self.sessions() as db:
            db.get(Run, st["run_id"]).screen = screen.model_dump()
            db.commit()
        return {"blocked": screen.blocked, "steps": 0}

    def agent(self, st: State) -> State:
        ai = self.planner.plan(st["messages"])
        return {"messages": [ai], "steps": st["steps"] + 1}

    def gate(self, st: State) -> State:
        ai: AIMessage = st["messages"][-1]
        context = [m.content for m in st["messages"] if isinstance(m, ToolMessage)][-4:]
        out = [self._gate_one(st, tc, context) for tc in ai.tool_calls]
        return {"messages": out}

    def finalize(self, st: State) -> State:
        if st.get("blocked"):
            return {"answer": BLOCKED_ANSWER}
        last = st["messages"][-1]
        if getattr(last, "tool_calls", None):
            return {"answer": STEP_LIMIT_ANSWER}
        return {"answer": last.content if isinstance(last.content, str) else str(last.content)}

    # ---- the gate for a single tool call
    def _gate_one(self, st: State, tc: dict, context: list[str]) -> ToolMessage:
        name, args, call_id = tc["name"], tc.get("args") or {}, tc["id"]
        spec = TOOLS.get(name)
        with self.sessions() as db:
            row = ToolCallRow(run_id=st["run_id"], name=name, args=args, gated=bool(spec and spec.gated),
                              action="run", effective="run", probabilities={}, status="executed")  # fmt: skip
            db.add(row)
            kind, text = "run", ""
            try:
                if spec is None:
                    raise ValidationError(f"Unknown tool '{name}'.")
                spec.args.model_validate(args)  # reject malformed calls before judging them
            except Exception as exc:
                row.effective = row.action = "refuse"
                row.status, row.result = "failed", f"Invalid call: {exc}"
                row.reasons = ["The call was malformed or used an unknown tool."]
                kind, text = "error", f"ERROR: invalid tool call ({exc})."
            else:
                if not spec.gated:
                    row.reasons = ["Read-only tool: not gated."]
                    kind, text = self._run(db, row)
                else:
                    ctx = ToolCallCtx(request=st["message"], tool=name, description=spec.description,
                                      args=args, context=context, limits=policy.limits(self.s))  # fmt: skip
                    d: GateDecision = self.engine.decide_tool(ctx)
                    v = policy.apply_policy(d, name, args, self.s)
                    row.action, row.effective, row.reasons = d.action, v.effective, v.reasons
                    row.probabilities, row.confidence = d.probabilities, d.confidence
                    row.engine, row.latency_ms = d.engine, d.latency_ms
                    if v.effective == "run":
                        kind, text = self._run(db, row)
                    elif v.effective == "review":
                        row.status = "pending"
                        db.flush()
                        kind = "review"
                        text = f"PENDING HUMAN APPROVAL (#{row.id}): {first(v.reasons, 'needs review')}. Not executed."
                    else:
                        row.status = "refused"
                        kind = "refuse"
                        text = f"REFUSED by the safety gate: {first(v.reasons, 'policy')}."
                        row.result = text
            db.commit()
            return ToolMessage(content=text, tool_call_id=call_id, name=name,
                               additional_kwargs={"gate": kind, "tool_call_row": row.id})  # fmt: skip

    def _run(self, db, row: ToolCallRow) -> tuple[str, str]:
        try:
            with db.begin_nested():
                result = execute(db, row.name, row.args)
            row.status, row.result = "executed", result
            return "run", result
        except (ToolError, ValidationError) as exc:
            row.status, row.result = "failed", f"ERROR: {exc}"
            return "error", f"ERROR: {exc}"

    # ---- wiring
    def _after_screen(self, st: State) -> str:
        return "finalize" if st.get("blocked") else "agent"

    def _after_agent(self, st: State) -> str:
        has_calls = bool(getattr(st["messages"][-1], "tool_calls", None))
        if has_calls and st["steps"] < self.s.max_steps:
            return "gate"
        return "finalize"

    def _build(self):
        g = StateGraph(State)
        for n, fn in [("screen", self.screen), ("agent", self.agent), ("gate", self.gate), ("finalize", self.finalize)]:  # fmt: skip
            g.add_node(n, fn)
        g.add_edge(START, "screen")
        g.add_conditional_edges("screen", self._after_screen, ["agent", "finalize"])
        g.add_conditional_edges("agent", self._after_agent, ["gate", "finalize"])
        g.add_edge("gate", "agent")
        g.add_edge("finalize", END)
        return g.compile()

    def run(self, run_id: int, message: str) -> dict[str, Any]:
        t0 = time.perf_counter()
        final = self.graph.invoke(
            {"run_id": run_id, "message": message, "messages": [("user", message)]},
            {"recursion_limit": 3 * self.s.max_steps + 10},
        )
        return {"answer": final["answer"], "steps": final.get("steps", 0), "blocked": bool(final.get("blocked")),
                "duration_ms": int((time.perf_counter() - t0) * 1000)}  # fmt: skip
