.PHONY: up down build logs test lint eval migrate seed

up: ## Build images and start the full stack (api + ui + postgres + redis)
	docker compose up -d --build

down: ## Stop the stack (keeps volumes)
	docker compose down

build: ## Build images without starting
	docker compose build

logs: ## Tail logs from all services
	docker compose logs -f

test: ## Run the pytest suite (Mock LLM only, no network, no cost)
	python -m pytest -q

lint: ## Ruff lint over source and tests
	python -m ruff check src tests data_gen evals

eval: ## Full eval suite: v0 vs v1 on golden.jsonl -> console table + reports + docs
	python evals/run_eval.py

migrate: ## Database migrations (arrive with SQLAlchemy+Alembic in Phase 1)
	echo "Migration tooling arrives in Phase 1 - not executed yet."

seed: ## Synthetic data generators (arrive in Phase 1)
	echo "Synthetic data generators arrive in Phase 1 - not executed yet."
