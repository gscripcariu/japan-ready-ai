# Beginner tip: type `make help` to see every command.
.PHONY: help install api web test eval lint demo-data

help:
	@grep -E '^[a-z-]+:.*## ' Makefile | awk 'BEGIN{FS=":.*## "}{printf "  make %-10s %s\n", $$1, $$2}'

install: ## Install Python and web dependencies
	python -m pip install -r requirements-dev.txt
	cd apps/web && npm install

api: ## Run the API on http://localhost:8000 (docs at /docs)
	uvicorn apps.api.main:app --reload --port 8000

web: ## Run the web app on http://localhost:3000
	cd apps/web && npm run dev

test: ## Run all automated tests
	python -m pytest -q

eval: ## Run the 5-profile evaluation harness
	python -m evaluations.evaluation

lint: ## Check code style
	ruff check .

demo-data: ## Regenerate the offline demo data the web app falls back to
	python scripts/export_demo_workspace.py
