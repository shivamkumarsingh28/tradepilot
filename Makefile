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
	py -m pytest -q

lint: ## Ruff lint over source and tests
	py -m ruff check src tests

eval: ## Full eval suite (arrives in Phase 3 with evals/run_eval.py)
	py -c "import pathlib; print('Eval suite arrives in Phase 3 - not executed yet.' if not pathlib.Path('evals/run_eval.py').exists() else 'Run: py evals/run_eval.py')"

migrate: ## Database migrations (arrive with SQLAlchemy+Alembic in Phase 1)
	echo "Migration tooling arrives in Phase 1 - not executed yet."

seed: ## Synthetic data generators (arrive in Phase 1)
	echo "Synthetic data generators arrive in Phase 1 - not executed yet."
