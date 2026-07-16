import asyncio
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine

from app.platform.configuration import get_settings
from tests.fixtures.database import admin_database_url

TEST_DATABASE = "truefox_prompt2_migration_test"


async def recreate_test_database() -> None:
    admin_url = make_url(admin_database_url()).set(database="postgres")
    engine = create_async_engine(admin_url, isolation_level="AUTOCOMMIT")
    async with engine.connect() as connection:
        await connection.execute(
            text(
                "DO $block$ BEGIN "
                "IF NOT EXISTS ("
                "SELECT 1 FROM pg_roles WHERE rolname='truefox_security_owner'"
                ") THEN "
                "CREATE ROLE truefox_security_owner NOLOGIN NOSUPERUSER "
                "NOCREATEDB NOCREATEROLE NOINHERIT BYPASSRLS; "
                "END IF; END $block$"
            )
        )
        await connection.execute(
            text("DROP DATABASE IF EXISTS truefox_prompt2_migration_test WITH (FORCE)")
        )
        await connection.execute(text("CREATE DATABASE truefox_prompt2_migration_test"))
    await engine.dispose()


async def drop_test_database() -> None:
    admin_url = make_url(admin_database_url()).set(database="postgres")
    engine = create_async_engine(admin_url, isolation_level="AUTOCOMMIT")
    async with engine.connect() as connection:
        await connection.execute(
            text("DROP DATABASE IF EXISTS truefox_prompt2_migration_test WITH (FORCE)")
        )
    await engine.dispose()


@pytest.mark.integration
def test_prompt2_migration_upgrade_downgrade_reupgrade_and_single_head(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    asyncio.run(recreate_test_database())
    migration_url = (
        make_url(admin_database_url())
        .set(database=TEST_DATABASE)
        .render_as_string(hide_password=False)
    )
    monkeypatch.setenv("MIGRATION_DATABASE_URL", migration_url)
    get_settings.cache_clear()
    config = Config(str(Path(__file__).parents[2] / "alembic.ini"))
    script = ScriptDirectory.from_config(config)
    assert list(script.get_heads()) == ["0003_signed_rls_context"]
    try:
        command.upgrade(config, "head")
        command.downgrade(config, "0001_initial_empty")
        command.upgrade(config, "head")
        command.current(config, check_heads=True)
    finally:
        get_settings.cache_clear()
        asyncio.run(drop_test_database())
