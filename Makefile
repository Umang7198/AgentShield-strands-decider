.DEFAULT_GOAL := help
.PHONY: help setup ingest run test lint types unit format decider check-decider check-llm eval eval-live eval-judge calibrate

help:            ## Show these commands
	@grep -E '^[a-z-]+:.*##' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  make %-14s %s\n", $$1, $$2}'

setup:           ## Install everything (run once)
	poetry install --with decider
	@test -f .env || (cp .env.example .env && echo "Created .env - add your LLM keys to it")
	@$(MAKE) ingest

ingest:          ## Load data/knowledge into the vector DB
	poetry run python -m backend.rag.ingest

run:             ## Start the app at http://127.0.0.1:8080
	poetry run python -m backend.main

test:            ## Lint, type check and tests, in parallel
	@$(MAKE) -j3 lint types unit

lint:
	poetry run ruff check .
	poetry run ruff format --check .

types:
	poetry run mypy backend evals

unit:
	poetry run pytest -q

format:          ## Fix formatting
	poetry run ruff format .
	poetry run ruff check --fix .

decider:         ## Run only the Decider model server (make run starts it for you)
	poetry run strands-decider serve StrandsAgents/strands-decider-2B-qwen3.5-v1-2610 --device mlx --port 8099

check-decider:   ## Is the Decider answering?
	poetry run python scripts/check_decider.py

check-llm:       ## Is your LLM endpoint working?
	poetry run python scripts/check_llm.py

eval:            ## Guard eval without any model (checks the harness)
	poetry run python -m evals.scripts.run_eval

eval-live:       ## Guard eval against the real Decider
	poetry run python -m evals.scripts.run_eval --live --modes full,policy,none --out evals/reports/shophelp-live.md

eval-judge:      ## Same questions answered by your LLM, for comparison
	poetry run python -m evals.scripts.run_judge --split all --out evals/reports/shophelp-judge.md

calibrate:       ## Choose thresholds from the live eval
	poetry run python -m evals.scripts.calibrate_thresholds --rows evals/reports/shophelp-live.json --write
