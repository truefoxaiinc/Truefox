# TrueFox AI Security Intelligence Platform

This repository currently contains the production-oriented backend foundation for the TrueFox
control plane. It is a Python 3.12 FastAPI modular monolith backed by PostgreSQL, with Redis as
non-durable infrastructure and private MinIO object storage. Prompt 1 intentionally contains no
business entities, authentication, queues, or ingestion behavior.

## Quick start (Linux/macOS)

Prerequisites: Docker with Compose v2, GNU Make, Python 3.12, and uv.

```sh
cp .env.example .env
make bootstrap
make up
make migrate
curl http://localhost:8000/health/live
curl http://localhost:8000/health/ready
make check
make test
```

Local `.env` values are development-only. Use independently managed secrets in staging and
production. API documentation is enabled outside production at `/docs`; production requires
`DOCS_ENABLED=true` explicitly.

## Commands

`make bootstrap`, `up`, `down`, `logs`, `test`, `test-unit`, `test-integration`, `lint`, `format`,
`typecheck`, `check`, `migrate`, `migration name="description"`, and `reset-local` provide the
supported workflow. `make test` runs the full unit and integration suite and therefore requires
the Compose dependencies. `make test-unit` does not require Docker. `reset-local` deletes local
Compose volumes and all their data.

The default is Compose v2. Environments that expose the standalone wrapper can override it:

```sh
make COMPOSE=docker-compose up
make COMPOSE=docker-compose test
```

## Windows PowerShell equivalents

```powershell
Copy-Item .env.example .env
Set-Location services/control-plane
uv sync --frozen
uv run pytest -m "not integration"
uv run ruff check .
uv run ruff format --check .
uv run mypy app tests
Set-Location ../..
docker compose up --build -d
docker compose run --rm control-plane alembic upgrade head
make COMPOSE=docker-compose test
```

See [backend documentation](services/control-plane/README.md) and
[ADR-001](docs/adr/ADR-001-backend-modular-monolith.md).
