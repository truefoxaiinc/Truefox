import json
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any, cast

import pytest
from pydantic import ValidationError

from app.platform.configuration import Settings
from app.platform.database.session import Database
from app.platform.telemetry import configure_logging
from app.platform.telemetry.logging import correlation_id_var


class FakeSession:
    def __init__(self) -> None:
        self.closed = False
        self.rolled_back = False

    async def rollback(self) -> None:
        self.rolled_back = True


class FakeFactory:
    def __init__(self, session: FakeSession) -> None:
        self.session = session

    @asynccontextmanager
    async def __call__(self) -> AsyncIterator[FakeSession]:
        try:
            yield self.session
        finally:
            self.session.closed = True


@pytest.mark.asyncio
async def test_database_session_closes_and_rolls_back() -> None:
    session = FakeSession()
    database = object.__new__(Database)
    cast(Any, database).session_factory = FakeFactory(session)
    generator = database.session()
    await anext(generator)
    with pytest.raises(RuntimeError):
        await generator.athrow(RuntimeError("fail"))
    assert session.rolled_back
    assert session.closed


def test_production_rejects_development_secrets() -> None:
    with pytest.raises(ValidationError, match="production requires"):
        Settings(APP_ENV="production")


def test_production_accepts_explicit_private_on_premises_endpoints() -> None:
    settings = Settings(
        APP_ENV="production",
        DATABASE_URL="postgresql+asyncpg://service:strong-db-password@10.20.0.10:5432/truefox",
        REDIS_URL="redis://:strong-redis-password@10.20.0.11:6379/0",
        S3_ENDPOINT="https://10.20.0.12:9000",
        S3_ACCESS_KEY="on-prem-access-key",
        S3_SECRET_KEY="strong-on-prem-secret",
    )
    assert settings.APP_ENV == "production"


def test_settings_and_logs_mask_secrets(capsys: Any) -> None:
    secret = "never-log-this-secret"
    settings = Settings(APP_ENV="test", S3_SECRET_KEY=secret)
    configure_logging("INFO", "test", (secret,))
    logging.getLogger("test").info("settings=%s accidental=%s", settings, secret)
    output = capsys.readouterr().err
    assert secret not in output
    assert "**********" in output
    record = json.loads(output)
    assert record["service"] == "control-plane"


def test_logging_redacts_embedded_urls_passwords_and_correlation_id(capsys: Any) -> None:
    database_url = "postgresql+asyncpg://user:db-secret@db.internal/truefox"
    redis_url = "redis://:redis-secret@redis.internal/0"
    s3_secret = "s3-super-secret"
    configure_logging(
        "INFO",
        "test",
        (database_url, redis_url, "db-secret", "redis-secret", s3_secret),
    )
    token = correlation_id_var.set("log-correlation")
    try:
        logging.getLogger("redaction-test").info(
            "database=%s redis=%s embedded=prefix-%s-suffix",
            database_url,
            redis_url,
            s3_secret,
        )
    finally:
        correlation_id_var.reset(token)
    output = capsys.readouterr().err
    assert "db-secret" not in output
    assert "redis-secret" not in output
    assert s3_secret not in output
    record = json.loads(output)
    assert record["correlation_id"] == "log-correlation"
