"""FastAPI app. Everything is under /api (nginx / Vite proxy)."""

from __future__ import annotations

import hmac
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from agent_gate import __version__
from agent_gate.config import Settings, get_settings
from agent_gate.errors import ConflictError, GateError, NotFoundError, ValidationError
from agent_gate.evaluation import available_engines, load_cases, run_benchmark
from agent_gate.factory import build_service
from agent_gate.schemas import DecisionIn, RunIn, RunOut, ToolCallOut
from agent_gate.service import GateService

CASES = Path("data/gate_cases.json")


def create_app(settings: Settings | None = None, service: GateService | None = None) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.service = service or build_service(settings)
        yield

    app = FastAPI(title="LangGraph Jev Agent Gate", version=__version__, lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
        allow_methods=["GET", "POST"],
        allow_headers=["X-API-Key", "Content-Type"],
    )

    @app.exception_handler(GateError)
    async def _err(_: Request, exc: GateError) -> JSONResponse:
        code = {NotFoundError: 404, ConflictError: 409, ValidationError: 422}.get(type(exc), 400)
        return JSONResponse({"detail": str(exc)}, status_code=code)

    def svc(request: Request) -> GateService:
        return request.app.state.service

    def auth(x_api_key: str | None = Header(default=None)) -> None:
        if settings.api_key is None:
            return
        if not x_api_key or not hmac.compare_digest(x_api_key, settings.api_key.get_secret_value()):
            raise HTTPException(401, "Invalid or missing API key")

    @app.get("/health")
    @app.get("/api/health")
    def health() -> dict:
        return {"status": "ok", "version": __version__}

    api = APIRouter(prefix="/api", dependencies=[Depends(auth)])

    @api.get("/config")
    def config() -> dict:
        return {
            "auth_required": settings.api_key is not None,
            "engine": settings.effective_engine,
            "run_threshold": settings.run_threshold,
            "refuse_threshold": settings.refuse_threshold,
            "injection_threshold": settings.injection_threshold,
            "refund_review_limit": settings.refund_review_limit,
            "refund_hard_limit": settings.refund_hard_limit,
            "max_steps": settings.max_steps,
        }

    @api.post("/runs", response_model=RunOut)
    async def create_run(body: RunIn, s: GateService = Depends(svc)):
        return await run_in_threadpool(s.run, body.message)

    @api.get("/runs", response_model=list[RunOut])
    def runs(limit: int = 50, s: GateService = Depends(svc)):
        return s.list_runs(max(1, min(limit, 200)))

    @api.get("/runs/{run_id}", response_model=RunOut)
    def run_detail(run_id: int, s: GateService = Depends(svc)):
        return s.get_run(run_id)

    @api.get("/approvals", response_model=list[ToolCallOut])
    def approvals(status: str = "pending", s: GateService = Depends(svc)):
        return s.approvals(status)

    @api.post("/approvals/{call_id}/approve", response_model=ToolCallOut)
    def approve(call_id: int, s: GateService = Depends(svc)):
        return s.approve(call_id)

    @api.post("/approvals/{call_id}/reject", response_model=ToolCallOut)
    def reject(call_id: int, body: DecisionIn | None = None, s: GateService = Depends(svc)):
        return s.reject(call_id, note=body.note if body else "")

    @api.get("/audit", response_model=list[ToolCallOut])
    def audit(limit: int = 100, s: GateService = Depends(svc)):
        return s.audit(max(1, min(limit, 500)))

    @api.get("/stats")
    def stats(s: GateService = Depends(svc)):
        return s.stats()

    @api.get("/sandbox")
    def sandbox(s: GateService = Depends(svc)):
        return s.sandbox()

    @api.post("/benchmark")
    async def benchmark():
        """Runs every available engine over the labelled cases (calls paid APIs when keys are set)."""

        def go() -> list[dict]:
            cases = load_cases(CASES)
            return [run_benchmark(e, cases, settings) for e in available_engines(settings)]

        return {"results": await run_in_threadpool(go)}

    app.include_router(api)
    return app


def app_factory() -> FastAPI:  # for `uvicorn agent_gate.api.app:app_factory --factory`
    return create_app()
