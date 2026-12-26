.DEFAULT_GOAL := help
.PHONY: help setup run test lint types unit format decider check-decider check-llm eval eval-live eval-judge calibrate

help:            ## Show these commands
	@grep -E '^[a-z-]+:.*##' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  make %-14s %s\n", $$1, $$2}'

setup:           ## Install everything (run once)
	poetry install --with decider
	@test -f .env || (cp .env.example .env && echo "Created .env - add your LLM keys to it")

run:             ## Start the app at http://127.0.0.1:8080
	poetry run python app.py

test:            ## Lint, type check and tests, in parallel
	@$(MAKE) -j3 lint types unit

lint:
	poetry run ruff check .
	poetry run ruff format --check .

types:
	poetry run mypy src

unit:
	poetry run pytest -q

format:          ## Fix formatting
	poetry run ruff format .
	poetry run ruff check --fix .
