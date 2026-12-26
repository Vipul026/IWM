.PHONY: install test lint format typecheck ci dev infra

install:
	python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"

test:
	.venv/bin/pytest --cov=iwm --cov-report=term-missing 2>/dev/null || .venv/bin/pytest

lint:
	.venv/bin/ruff check src tests

format:
	.venv/bin/ruff format src tests

typecheck:
	.venv/bin/mypy src

ci: lint typecheck test

dev:
	.venv/bin/uvicorn iwm.api:app --reload --host 127.0.0.1 --port 8000

infra:
	docker compose up -d
