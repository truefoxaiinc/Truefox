COMPOSE ?= docker compose
UV ?= uv
BACKEND := services/control-plane
UV_CACHE_DIR ?= $(abspath $(BACKEND)/.uv-cache)
export UV_CACHE_DIR

.PHONY: bootstrap up down logs test test-unit test-integration lint format typecheck check migrate migration openapi reset-local
bootstrap:
	@test -f .env || cp .env.example .env
	cd $(BACKEND) && $(UV) sync --frozen

up:
	$(COMPOSE) up --build -d
down:
	$(COMPOSE) down
logs:
	$(COMPOSE) logs -f control-plane
test:
	cd $(BACKEND) && $(UV) run pytest
test-unit:
	cd $(BACKEND) && $(UV) run pytest -m "not integration"
test-integration:
	cd $(BACKEND) && $(UV) run pytest -m integration
lint:
	cd $(BACKEND) && $(UV) run ruff check .
format:
	cd $(BACKEND) && $(UV) run ruff format .
typecheck:
	cd $(BACKEND) && $(UV) run mypy app tests
check: lint typecheck
	cd $(BACKEND) && $(UV) run ruff format --check .
	$(MAKE) test-unit
migrate:
	$(COMPOSE) run --rm control-plane alembic upgrade head
migration:
	@test -n "$(name)" || (echo 'Usage: make migration name="description"' && exit 1)
	cd $(BACKEND) && $(UV) run alembic revision --autogenerate -m "$(name)"
openapi:
	cd $(BACKEND) && $(UV) run python scripts/generate_openapi.py
reset-local:
	$(COMPOSE) down --volumes --remove-orphans
