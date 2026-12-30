from agent_gate.engines.base import DecisionEngine
from agent_gate.engines.heuristic import HeuristicEngine


def build_engine(settings, name: str | None = None, model=None) -> DecisionEngine:
    name = name or settings.effective_engine
    if name == "heuristic":
        return HeuristicEngine()
    if name == "jev":
        from agent_gate.engines.jev import JevEngine

        return JevEngine.from_settings(settings)
    from agent_gate.engines.llm import LlmEngine
    from agent_gate.planner import build_chat_model

    return LlmEngine(model or build_chat_model(settings))


__all__ = ["DecisionEngine", "HeuristicEngine", "build_engine"]
