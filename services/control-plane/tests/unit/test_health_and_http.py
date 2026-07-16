import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import pytest
from fastapi import Query
from httpx import ASGITransport, AsyncClient

from app.main import create_app
from app.platform.configuration import Settings
from app.platform.telemetry.logging import correlation_id_var


class Healthy:
    async def ping(self) -> bool:
        return True


class Unhealthy:
    async def ping(self) -> bool:
        return False


class Slow:
    async def ping(self) -> bool:
        await asyncio.sleep(1)
        return True


class Storage:
    def __init__(self, healthy: bool) -> None:
        self.healthy = healthy

    def bucket_exists(self) -> bool:
        return self.healthy


@asynccontextmanager
async def client_for(app: Any) -> AsyncIterator[AsyncClient]:
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


@pytest.mark.asyncio
async def test_live_response_and_generated_correlation_id() -> None:
    app = create_app(Settings(APP_ENV="test", APP_VERSION="9.8.7"))
    async with client_for(app) as client:
        response = await client.get("/health/live")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "control-plane", "version": "9.8.7"}
    assert response.headers["x-correlation-id"]


@pytest.mark.asyncio
async def test_every_response_contains_correlation_id() -> None:
    app = create_app(Settings(APP_ENV="test"))
    async with client_for(app) as client:
        response = await client.get("/does-not-exist")
    assert response.status_code == 404
    assert response.headers["x-correlation-id"]


@pytest.mark.asyncio
async def test_valid_correlation_id_is_preserved() -> None:
    app = create_app(Settings(APP_ENV="test"))
    async with client_for(app) as client:
        response = await client.get("/health/live", headers={"X-Correlation-ID": "client-123"})
    assert response.headers["x-correlation-id"] == "client-123"


@pytest.mark.asyncio
async def test_oversized_correlation_id_is_replaced() -> None:
    app = create_app(Settings(APP_ENV="test"))
    async with client_for(app) as client:
        response = await client.get("/health/live", headers={"X-Correlation-ID": "a" * 129})
    assert response.status_code == 200
    assert response.headers["x-correlation-id"] != "a" * 129
    assert len(response.headers["x-correlation-id"]) == 36


@pytest.mark.asyncio
async def test_unsafe_correlation_id_is_replaced() -> None:
    app = create_app(Settings(APP_ENV="test"))
    async with client_for(app) as client:
        response = await client.get("/health/live", headers={"X-Correlation-ID": "unsafe value"})
    assert response.status_code == 200
    assert response.headers["x-correlation-id"] != "unsafe value"
    assert len(response.headers["x-correlation-id"]) == 36


@pytest.mark.asyncio
async def test_correlation_context_isolated_between_concurrent_requests() -> None:
    app = create_app(Settings(APP_ENV="test"))

    @app.get("/correlation-context")
    async def correlation_context() -> dict[str, str]:
        await asyncio.sleep(0.01)
        return {"correlation_id": correlation_id_var.get()}

    async with client_for(app) as client:
        first, second = await asyncio.gather(
            client.get("/correlation-context", headers={"X-Correlation-ID": "request-one"}),
            client.get("/correlation-context", headers={"X-Correlation-ID": "request-two"}),
        )
    assert first.json()["correlation_id"] == "request-one"
    assert second.json()["correlation_id"] == "request-two"


@pytest.mark.asyncio
async def test_correlation_context_is_cleared_after_request() -> None:
    app = create_app(Settings(APP_ENV="test"))
    token = correlation_id_var.set("outer-context")
    try:
        async with client_for(app) as client:
            response = await client.get(
                "/health/live", headers={"X-Correlation-ID": "request-context"}
            )
        assert response.headers["x-correlation-id"] == "request-context"
        assert correlation_id_var.get() == "outer-context"
    finally:
        correlation_id_var.reset(token)


@pytest.mark.asyncio
async def test_validation_errors_are_problem_json() -> None:
    app = create_app(Settings(APP_ENV="test"))

    @app.get("/validated")
    async def validated(value: int = Query()) -> dict[str, int]:
        return {"value": value}

    async with client_for(app) as client:
        response = await client.get("/validated?value=nope")
    assert response.status_code == 422
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.json()["correlation_id"] == response.headers["x-correlation-id"]


@pytest.mark.asyncio
async def test_unexpected_errors_are_sanitized() -> None:
    app = create_app(Settings(APP_ENV="test"))

    @app.get("/explode")
    async def explode() -> None:
        raise RuntimeError("database password is secret")

    async with client_for(app) as client:
        response = await client.get("/explode")
    assert response.status_code == 500
    assert response.headers["content-type"].startswith("application/problem+json")
    assert "secret" not in response.text
    assert "Traceback" not in response.text


@pytest.mark.asyncio
async def test_ready_when_all_dependencies_are_healthy() -> None:
    app = create_app(Settings(APP_ENV="test"))
    app.state.database = Healthy()
    app.state.redis = Healthy()
    app.state.storage = Storage(True)
    async with client_for(app) as client:
        response = await client.get("/health/ready")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


@pytest.mark.asyncio
async def test_ready_is_sanitized_when_dependency_is_unavailable() -> None:
    app = create_app(Settings(APP_ENV="test"))
    app.state.database = Unhealthy()
    app.state.redis = Healthy()
    app.state.storage = Storage(True)
    async with client_for(app) as client:
        response = await client.get("/health/ready")
    assert response.status_code == 503
    assert response.json()["dependencies"]["postgresql"] == "unavailable"
    assert "url" not in response.text.lower()
    assert "password" not in response.text.lower()
    assert "exception" not in response.text.lower()
    assert "traceback" not in response.text.lower()


@pytest.mark.asyncio
async def test_ready_times_out_slow_dependency() -> None:
    app = create_app(Settings(APP_ENV="test", DEPENDENCY_TIMEOUT_SECONDS=0.2))
    app.state.database = Slow()
    app.state.redis = Healthy()
    app.state.storage = Storage(True)
    async with client_for(app) as client:
        response = await client.get("/health/ready")
    assert response.status_code == 503
    assert response.json()["dependencies"] == {
        "postgresql": "unavailable",
        "redis": "ready",
        "object_storage": "ready",
    }
