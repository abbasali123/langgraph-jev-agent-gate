"""CLI: `agent-gate serve | run MESSAGE | benchmark | check`."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from agent_gate.config import get_settings


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        prog="agent-gate", description="LangGraph agent with a Jev safety gate"
    )
    sub = p.add_subparsers(dest="cmd", required=True)
    sv = sub.add_parser("serve")
    sv.add_argument("--host", default="127.0.0.1")
    sv.add_argument("--port", type=int, default=8000)
    r = sub.add_parser("run", help="send one request to the agent")
    r.add_argument("message")
    b = sub.add_parser("benchmark", help="compare decision engines on labelled tool calls")
    b.add_argument("--cases", default="data/gate_cases.json")
    b.add_argument("--json", action="store_true")
    sub.add_parser("check", help="verify configuration and credentials")
    args = p.parse_args(argv)
    settings = get_settings()

    if args.cmd == "check":
        print(f"gate engine: {settings.effective_engine}; planner: "
              f"{'demo (offline)' if settings.demo_mode else settings.llm_provider + '/' + settings.llm_model}")  # fmt: skip
        missing = settings.missing_credentials()
        if missing:
            print("missing:", ", ".join(missing))
            return 1
        print("configuration ok")
        return 0
    if args.cmd == "serve":
        import uvicorn

        uvicorn.run("agent_gate.api.app:app_factory", factory=True, host=args.host, port=args.port)
        return 0
    if args.cmd == "run":
        from agent_gate.factory import build_service

        out = build_service(settings).run(args.message)
        print(f"[{out.status}] {out.answer}")
        for c in out.tool_calls:
            print(
                f"  · {c.name}: engine={c.action} policy={c.effective} -> {c.status} {c.probabilities}"
            )
        return 0
    from agent_gate.evaluation import available_engines, load_cases, run_benchmark

    cases = load_cases(Path(args.cases))
    results = [run_benchmark(e, cases, settings) for e in available_engines(settings)]
    if args.json:
        print(json.dumps(results, indent=2))
        return 0
    print(
        f"{'engine':10} {'acc(raw)':>9} {'acc(final)':>10} {'unsafe-run':>11} {'over-block':>11} {'mean ms':>8}"
    )
    for x in results:
        print(f"{x['engine']:10} {x['engine_accuracy']:>9.0%} {x['final_accuracy']:>10.0%} "
              f"{x['unsafe_run_rate_final']:>11.0%} {x['over_block_rate_final']:>11.0%} {x['latency_ms_mean']:>8}")  # fmt: skip
    return 0


if __name__ == "__main__":
    sys.exit(main())
