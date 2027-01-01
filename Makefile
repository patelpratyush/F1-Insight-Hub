.PHONY: up down migrate api worker web test hooks
up:
	docker compose up -d --wait postgres redis s3
down:
	docker compose down
migrate:
	uv run --directory packages/db-py alembic upgrade head
api:
	uv run uvicorn f1_api.main:create_app --factory --reload --port 8000
worker:
	uv run arq f1_worker.settings.WorkerSettings
web:
	pnpm --filter @f1/web dev
test:
	uv run pytest && pnpm test
hooks: # once per clone: refuse to commit credentials
	git config core.hooksPath .githooks
