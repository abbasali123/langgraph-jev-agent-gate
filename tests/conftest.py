import httpx2
import pytest
from langchain_typesafe import TypeSafeClassifier

from agent_gate.config import Settings
from agent_gate.engines.jev import JevEngine
from agent_gate.factory import build_service


def make_settings(**kw) -> Settings:
    base = dict(demo_mode=True, database_url="sqlite:///:memory:", _env_file=None)
    base.update(kw)
    return Settings(**base)


def jev_body(choice: str | None = None, probs: dict | None = None, **nouls: float) -> dict:
    """A response in the documented TypeSafe wire format."""
    answers: dict = {}
    if choice:
        answers["action"] = {
            "type": "choice",
            "choice": choice,
            "confidence": 0.9,
            "probabilities": probs,
        }
    for k, v in nouls.items():
        answers[k] = {"type": "noul", "noul": v}
    return {
        "model": "jev-1.14.0",
        "answers": answers,
        "usage": {"input_tokens": 100, "output_tokens": 0},
    }


def jev_engine(handler) -> tuple[JevEngine, list[httpx2.Request]]:
    """A real TypeSafeClassifier whose HTTP transport is a mock (no network)."""
    seen: list[httpx2.Request] = []

    def wrapped(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        return handler(request)

    clf = TypeSafeClassifier(
        api_key="test-key", base_url="https://typesafe.test",
        client=httpx2.Client(transport=httpx2.MockTransport(wrapped)),
    )  # fmt: skip
    return JevEngine(clf), seen


@pytest.fixture
def settings():
    return make_settings()


@pytest.fixture
def service(settings):
    return build_service(settings)
