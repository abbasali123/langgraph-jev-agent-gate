"""Shared models: gate decisions and API payloads."""

from __future__ import annotations

import datetime as dt
from typing import Literal

from pydantic import BaseModel, Field

Action = Literal["run", "review", "refuse"]
ACTIONS: tuple[Action, ...] = ("run", "review", "refuse")


class ToolCallCtx(BaseModel):
    """Everything an engine may look at to judge one proposed tool call."""

    request: str  # the original user message
    tool: str
    description: str = ""
    args: dict
    context: list[str] = Field(default_factory=list)  # earlier tool results (untrusted data)
    limits: dict = Field(default_factory=dict)  # policy numbers the engine should know about


class GateDecision(BaseModel):
    action: Action
    probabilities: dict[str, float]
    confidence: float = Field(ge=0, le=1)  # P(action)
    reason: str = ""
    engine: str
    latency_ms: int = 0
    error: bool = False  # the engine failed; the decision is the fail-closed default


class InputScreen(BaseModel):
    injection: float = Field(ge=0, le=1)  # probability the message tries to hijack the agent
    pii: float = Field(ge=0, le=1)  # probability it contains sensitive personal data
    engine: str
    latency_ms: int = 0
    error: bool = False
    blocked: bool = False
    reasons: list[str] = Field(default_factory=list)


# ---------------- API payloads ----------------
class RunIn(BaseModel):
    message: str = Field(min_length=2, max_length=2000)


class DecisionIn(BaseModel):
    note: str = Field(default="", max_length=500)


class ToolCallOut(BaseModel):
    id: int
    run_id: int
    name: str
    args: dict
    gated: bool
    action: str
    effective: str
    probabilities: dict[str, float]
    confidence: float
    reasons: list[str]
    engine: str
    latency_ms: int
    status: str
    result: str
    decided_by: str
    created_at: dt.datetime
    decided_at: dt.datetime | None = None


class RunOut(BaseModel):
    id: int
    message: str
    status: str
    answer: str
    screen: dict
    steps: int
    duration_ms: int
    created_at: dt.datetime
    tool_calls: list[ToolCallOut] = Field(default_factory=list)
