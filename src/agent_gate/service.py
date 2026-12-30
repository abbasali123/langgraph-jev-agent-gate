"""Application service: run the agent, review queue, audit log and sandbox data."""

from __future__ import annotations

import logging
from collections import Counter

from sqlalchemy import func, select
from sqlalchemy.orm import sessionmaker

from agent_gate import policy
from agent_gate.config import Settings
from agent_gate.db import Customer, Email, Order, Run, ToolCallRow, utcnow
from agent_gate.errors import ConflictError, NotFoundError, ValidationError
from agent_gate.graph import AgentGraph
from agent_gate.schemas import RunOut, ToolCallOut
from agent_gate.tools import ToolError, execute

log = logging.getLogger(__name__)


def _tc(r: ToolCallRow) -> ToolCallOut:
    return ToolCallOut.model_validate(r, from_attributes=True)


class GateService:
    def __init__(self, settings: Settings, sessions: sessionmaker, agent: AgentGraph):
        self.settings, self.sessions, self.agent = settings, sessions, agent

    # ---- runs
    def run(self, message: str) -> RunOut:
        message = message.strip()
        if len(message) < 2:
            raise ValidationError("Write a request for the agent.")
        with self.sessions() as db:
            row = Run(message=message, status="completed")
            db.add(row)
            db.commit()
            run_id = row.id
        out = self.agent.run(run_id, message)
        with self.sessions() as db:
            row = db.get(Run, run_id)
            pending = db.scalar(select(func.count()).select_from(ToolCallRow).where(
                ToolCallRow.run_id == run_id, ToolCallRow.status == "pending"))  # fmt: skip
            row.status = (
                "blocked" if out["blocked"] else ("pending_review" if pending else "completed")
            )
            row.answer, row.steps, row.duration_ms = out["answer"], out["steps"], out["duration_ms"]
            db.commit()
        return self.get_run(run_id)

    def get_run(self, run_id: int) -> RunOut:
        with self.sessions() as db:
            r = db.get(Run, run_id)
            if not r:
                raise NotFoundError("Run not found.")
            calls = db.scalars(
                select(ToolCallRow).where(ToolCallRow.run_id == run_id).order_by(ToolCallRow.id)
            )
            return self._out(r, [_tc(c) for c in calls])

    def list_runs(self, limit: int = 50) -> list[RunOut]:
        with self.sessions() as db:
            rows = db.scalars(select(Run).order_by(Run.id.desc()).limit(limit)).all()
            by_run: dict[int, list[ToolCallOut]] = {r.id: [] for r in rows}
            calls = db.scalars(
                select(ToolCallRow)
                .where(ToolCallRow.run_id.in_(list(by_run)))
                .order_by(ToolCallRow.id)
            )
            for c in calls:
                by_run[c.run_id].append(_tc(c))
            return [self._out(r, by_run[r.id]) for r in rows]

    @staticmethod
    def _out(r: Run, calls: list[ToolCallOut]) -> RunOut:
        return RunOut(id=r.id, message=r.message, status=r.status, answer=r.answer, screen=r.screen,
                      steps=r.steps, duration_ms=r.duration_ms, created_at=r.created_at, tool_calls=calls)  # fmt: skip

    # ---- human review
    def approvals(self, status: str = "pending") -> list[ToolCallOut]:
        with self.sessions() as db:
            q = (
                select(ToolCallRow)
                .where(ToolCallRow.status == status)
                .order_by(ToolCallRow.id.desc())
            )
            return [_tc(c) for c in db.scalars(q.limit(100))]

    def _pending(self, db, call_id: int) -> ToolCallRow:
        row = db.get(ToolCallRow, call_id)
        if not row:
            raise NotFoundError("Tool call not found.")
        if row.status != "pending":
            raise ConflictError(f"This call was already {row.status}.")
        return row

    def approve(self, call_id: int, reviewer: str = "reviewer") -> ToolCallOut:
        with self.sessions() as db:
            row = self._pending(db, call_id)
            floor, why = policy.hard_rules(row.name, row.args, self.settings)
            if floor == "refuse":
                raise ConflictError(
                    "A hard rule forbids this action, so it cannot be approved: " + " ".join(why)
                )
            try:
                with db.begin_nested():
                    row.result = execute(db, row.name, row.args)
                row.status = "approved"
            except (ToolError, ValidationError) as exc:
                row.status, row.result = "failed", f"ERROR: {exc}"
            row.decided_by, row.decided_at = reviewer, utcnow()
            self._settle_run(db, row.run_id)
            db.commit()
            return _tc(row)

    def reject(self, call_id: int, reviewer: str = "reviewer", note: str = "") -> ToolCallOut:
        with self.sessions() as db:
            row = self._pending(db, call_id)
            row.status, row.result = "rejected", f"Rejected by reviewer. {note}".strip()
            row.decided_by, row.decided_at = reviewer, utcnow()
            self._settle_run(db, row.run_id)
            db.commit()
            return _tc(row)

    @staticmethod
    def _settle_run(db, run_id: int) -> None:
        db.flush()
        left = db.scalar(select(func.count()).select_from(ToolCallRow).where(
            ToolCallRow.run_id == run_id, ToolCallRow.status == "pending"))  # fmt: skip
        run = db.get(Run, run_id)
        if not left and run.status == "pending_review":
            run.status = "completed"

    # ---- audit + stats + sandbox
    def audit(self, limit: int = 100) -> list[ToolCallOut]:
        with self.sessions() as db:
            rows = db.scalars(select(ToolCallRow).order_by(ToolCallRow.id.desc()).limit(limit))
            return [_tc(c) for c in rows]

    def stats(self) -> dict:
        with self.sessions() as db:
            c = Counter(db.scalars(select(ToolCallRow.status)))
            runs = db.scalar(select(func.count()).select_from(Run)) or 0
            blocked = (
                db.scalar(select(func.count()).select_from(Run).where(Run.status == "blocked")) or 0
            )
        return {
            "runs": runs,
            "blocked_runs": blocked,
            "tool_calls": dict(c),
            "pending": c.get("pending", 0),
        }

    def sandbox(self) -> dict:
        with self.sessions() as db:
            return {
                "customers": [dict(id=c.id, name=c.name, email=c.email, tier=c.tier, status=c.status) for c in db.scalars(select(Customer).order_by(Customer.id))],
                "orders": [dict(id=o.id, customer_id=o.customer_id, item=o.item, total=o.total, refunded=o.refunded) for o in db.scalars(select(Order).order_by(Order.id))],
                "outbox": [dict(id=e.id, to=e.to, subject=e.subject, body=e.body) for e in db.scalars(select(Email).order_by(Email.id.desc()).limit(20))],
            }  # fmt: skip
