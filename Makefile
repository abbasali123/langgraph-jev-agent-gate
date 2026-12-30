.PHONY: install test lint run web benchmark

install:
	uv venv --python 3.12 && uv pip install -e ".[dev]" && cd frontend && npm ci
test:
	.venv/bin/pytest -q && cd frontend && npm test
lint:
	.venv/bin/ruff check . && .venv/bin/ruff format --check . && cd frontend && npm run typecheck
run:
	.venv/bin/agent-gate serve
web:
	cd frontend && npm run dev
benchmark:
	.venv/bin/agent-gate benchmark
