from typing import Any

import pytest
from fastapi import FastAPI

import app.main as app_main
from app.platform.configuration import Settings


def test_application_import_and_construction_do_not_initialize_infrastructure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail_if_constructed(*args: Any, **kwargs: Any) -> None:
        raise AssertionError("infrastructure initialized before lifespan")

    monkeypatch.setattr(app_main, "Database", fail_if_constructed)
    monkeypatch.setattr(app_main, "RedisClient", fail_if_constructed)
    monkeypatch.setattr(app_main, "ObjectStorage", fail_if_constructed)
    application = app_main.create_app(Settings(APP_ENV="test"))
    assert isinstance(app_main.app, FastAPI)
    assert isinstance(application, FastAPI)
    assert not hasattr(application.state, "database")


@pytest.mark.asyncio
async def test_partial_startup_failure_closes_initialized_resources(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    closed = False
    redis_closed = False

    class FakeDatabase:
        def __init__(self, url: str) -> None:
            self.url = url

        async def close(self) -> None:
            nonlocal closed
            closed = True

    class FakeRedis:
        def __init__(self, url: str) -> None:
            self.url = url

        async def connect(self) -> None:
            return None

        async def close(self) -> None:
            nonlocal redis_closed
            redis_closed = True

    class FailingStorage:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            raise RuntimeError("storage initialization failed")

    monkeypatch.setattr(app_main, "Database", FakeDatabase)
    monkeypatch.setattr(app_main, "RedisClient", FakeRedis)
    monkeypatch.setattr(app_main, "ObjectStorage", FailingStorage)
    application = app_main.create_app(Settings(APP_ENV="test"))
    with pytest.raises(RuntimeError, match="storage initialization failed"):
        async with application.router.lifespan_context(application):
            pass
    assert closed
    assert redis_closed


@pytest.mark.asyncio
async def test_successful_shutdown_closes_all_resources(monkeypatch: pytest.MonkeyPatch) -> None:
    closed: set[str] = set()

    class FakeDatabase:
        def __init__(self, url: str) -> None:
            self.url = url

        async def close(self) -> None:
            closed.add("database")

    class FakeRedis:
        def __init__(self, url: str) -> None:
            self.url = url

        async def connect(self) -> None:
            return None

        async def close(self) -> None:
            closed.add("redis")

    class FakeStorage:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            return None

        def close(self) -> None:
            closed.add("storage")

    monkeypatch.setattr(app_main, "Database", FakeDatabase)
    monkeypatch.setattr(app_main, "RedisClient", FakeRedis)
    monkeypatch.setattr(app_main, "ObjectStorage", FakeStorage)
    application = app_main.create_app(Settings(APP_ENV="test"))
    async with application.router.lifespan_context(application):
        assert not closed
    assert closed == {"database", "redis", "storage"}
