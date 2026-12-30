"""Wire settings, database, models, engine and graph into a GateService."""

from __future__ import annotations

from agent_gate.config import Settings, configure_environment
from agent_gate.db import Base, make_engine, make_session_factory
from agent_gate.engines import build_engine
from agent_gate.graph import AgentGraph
from agent_gate.planner import ChatPlanner, DemoPlanner, build_chat_model
from agent_gate.service import GateService
from agent_gate.tools import seed


def build_service(settings: Settings, planner=None, engine=None) -> GateService:
    configure_environment(settings)
    db_engine = make_engine(settings.database_url)
    if settings.auto_create_tables:
        Base.metadata.create_all(db_engine)
    sessions = make_session_factory(db_engine)
    with sessions() as db:
        seed(db)
    if planner is None:
        planner = DemoPlanner() if settings.demo_mode else ChatPlanner(build_chat_model(settings))
    if engine is None:
        engine = build_engine(settings)
    return GateService(settings, sessions, AgentGraph(planner, engine, sessions, settings))
