.PHONY: install up down migrate revision seed verify test lint evals evals-dry-run run keygen web sync agent new-plugin rag-ingest rag-search approve hitl-list webhook-demo webhook-register

install:
	pip install -e ".[dev]"

up:
	docker compose up -d db

down:
	docker compose down

migrate:
	alembic upgrade head

revision:
	alembic revision --autogenerate -m "$(m)"

seed:
	python scripts/seed_demo.py

verify:
	python scripts/verify_setup.py

test:
	pytest

lint:
	ruff check src tests scripts

keygen:
	python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"

run:
	uvicorn agentkit.api.main:app --reload --port 8000

evals:
	python scripts/run_evals.py --concurrency $(or $(c),4)

evals-dry-run:
	python scripts/run_evals.py --dry-run

tune:
	python scripts/run_tuning.py --tool $(or $(tool),search_issues) --trials $(or $(trials),3) --temperature $(or $(temp),0.7)

web:
	cd frontend && npm run dev

sync:
	python scripts/sync_confluence.py --space $(or $(space),EW) --concurrency $(or $(c),8) --benchmark

agent:
	python scripts/run_agent.py --prompt "$(prompt)" --auth $(or $(auth),basic)

new-plugin:
	python scripts/new_plugin.py --name "$(name)"

rag-ingest:
	python -m agentkit.rag.cli ingest --dir $(dir)

rag-search:
	python -m agentkit.rag.cli search --query "$(q)" --k $(or $(k),5)

approve:
	python -m agentkit.hitl.cli decide --id $(id) --decision $(or $(d),approve) --by octavian

hitl-list:
	python -m agentkit.hitl.cli list

webhook-demo:
	python scripts/send_test_webhook.py --kind $(or $(kind),issue)

webhook-register:
	python scripts/register_webhook.py --url $(url) --auth $(or $(auth),basic)