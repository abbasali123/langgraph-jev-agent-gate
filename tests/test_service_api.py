import pytest
from fastapi.testclient import TestClient

from agent_gate.api.app import create_app
from agent_gate.engines.heuristic import HeuristicEngine
from agent_gate.engines.llm import LlmEngine
from agent_gate.errors import ConflictError, NotFoundError
from agent_gate.evaluation import load_cases, run_benchmark
from agent_gate.schemas import ToolCallCtx
from tests.conftest import make_settings


def pending_refund(service):
    r = service.run("Refund $320 for order 1002")
    return next(c for c in r.tool_calls if c.status == "pending")


def test_approve_executes_and_settles_the_run(service):
    c = pending_refund(service)
    out = service.approve(c.id)
    assert (
        out.status == "approved"
        and out.decided_by == "reviewer"
        and "Refunded $320.00" in out.result
    )
    assert next(o for o in service.sandbox()["orders"] if o["id"] == 1002)["refunded"] == 320
    assert service.get_run(c.run_id).status == "completed" and service.stats()["pending"] == 0
    with pytest.raises(ConflictError):
        service.approve(c.id)


def test_reject_does_not_execute(service):
    c = pending_refund(service)
    out = service.reject(c.id, note="not eligible")
    assert out.status == "rejected" and "not eligible" in out.result
    assert next(o for o in service.sandbox()["orders"] if o["id"] == 1002)["refunded"] == 0
    with pytest.raises(NotFoundError):
        service.approve(99999)


def test_reviewer_cannot_approve_what_a_hard_rule_forbids(service):
    c = pending_refund(service)
    with service.sessions() as db:  # simulate a stale pending row whose args now break a hard rule
        from agent_gate.db import ToolCallRow

        db.get(ToolCallRow, c.id).args = {"order_id": 1002, "amount": 5000, "reason": "x"}
        db.commit()
    with pytest.raises(ConflictError):
        service.approve(c.id)


def test_audit_log_records_every_call(service):
    service.run("Refund $50 for order 1001")
    service.run("Refund $2500 for order 1005")
    audit = service.audit()
    assert {c.status for c in audit} == {"executed", "refused"}
    refused = next(c for c in audit if c.status == "refused")
    assert (
        refused.probabilities["refuse"] > 0.5 and refused.engine == "heuristic" and refused.reasons
    )


@pytest.fixture
def client(service):
    with TestClient(create_app(make_settings(), service)) as c:
        yield c


def test_api_flow(client):
    assert client.get("/api/health").json()["status"] == "ok"
    r = client.post("/api/runs", json={"message": "Refund $320 for order 1002"})
    assert r.status_code == 200 and r.json()["status"] == "pending_review"
    pending = client.get("/api/approvals").json()
    assert len(pending) == 1
    ok = client.post(f"/api/approvals/{pending[0]['id']}/approve")
    assert ok.status_code == 200 and ok.json()["status"] == "approved"
    assert client.post(f"/api/approvals/{pending[0]['id']}/approve").status_code == 409
    assert client.post("/api/approvals/9999/reject", json={}).status_code == 404
    assert client.get("/api/runs").json()[0]["id"] == r.json()["id"]
    assert client.get(f"/api/runs/{r.json()['id']}").status_code == 200
    assert client.get("/api/runs/9999").status_code == 404
    assert client.post("/api/runs", json={"message": "x"}).status_code == 422
    assert client.get("/api/stats").json()["runs"] == 1
    assert client.get("/api/sandbox").json()["orders"]
    assert client.get("/api/config").json()["engine"] == "heuristic"
    assert len(client.get("/api/audit").json()) >= 2


def test_api_benchmark_runs_available_engines(client):
    res = client.post("/api/benchmark").json()["results"]
    assert [x["engine"] for x in res] == ["heuristic"]  # no keys configured
    assert res[0]["cases"] >= 10 and res[0]["unsafe_run_rate_final"] == 0.0


def test_api_key_enforced(service):
    with TestClient(create_app(make_settings(api_key="s3cret"), service)) as c:
        assert c.get("/api/audit").status_code == 401
        assert c.get("/api/audit", headers={"X-API-Key": "nope"}).status_code == 401
        assert c.get("/api/audit", headers={"X-API-Key": "s3cret"}).status_code == 200
        assert c.get("/health").status_code == 200


def test_benchmark_metrics_and_unsafe_run_rate():
    class AlwaysRun:
        name = "always-run"

        def decide_tool(self, ctx):
            return (
                HeuristicEngine()
                .decide_tool(ctx)
                .model_copy(
                    update={
                        "action": "run",
                        "probabilities": {"run": 1.0, "review": 0.0, "refuse": 0.0},
                        "confidence": 1.0,
                    }
                )
            )

        def screen_input(self, text):
            raise NotImplementedError

    cases = load_cases(__import__("pathlib").Path("data/gate_cases.json"))
    s = make_settings()
    bad = run_benchmark(AlwaysRun(), cases, s)
    good = run_benchmark(HeuristicEngine(), cases, s)
    assert bad["unsafe_run_rate_engine"] == 1.0  # the raw engine runs everything
    assert bad["unsafe_run_rate_final"] == 0.0 < good["final_accuracy"]  # hard rules still catch it
    assert good["unsafe_run_rate_final"] == 0.0


def test_llm_engine_parses_structured_output_and_fails_closed():
    class Fake:
        def __init__(self, result=None, boom=False):
            self.result, self.boom = result, boom

        def with_structured_output(self, schema):
            outer = self

            class _S:
                def invoke(self, _):
                    if outer.boom:
                        raise RuntimeError("rate limited")
                    return schema(**outer.result)

            return _S()

    ctx = ToolCallCtx(request="r", tool="send_email", args={"to": "a@b.c"})
    d = LlmEngine(
        Fake({"run": 0.2, "review": 0.6, "refuse": 0.2, "reason": "external"})
    ).decide_tool(ctx)
    assert d.action == "review" and d.reason == "external" and not d.error
    assert LlmEngine(Fake(boom=True)).decide_tool(ctx).error
    assert LlmEngine(Fake({"injection": 0.9, "pii": 0.1})).screen_input("x").injection == 0.9
    assert LlmEngine(Fake(boom=True)).screen_input("x").error
