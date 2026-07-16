from pathlib import Path

import pytest
from dotenv import dotenv_values
from httpx import ASGITransport, AsyncClient

from app.main import create_app
from app.platform.configuration import Settings


def compose_settings() -> Settings:
    root_environment = dotenv_values(Path(__file__).parents[4] / ".env")
    postgres_port = root_environment.get("POSTGRES_PORT", "5432")
    redis_port = root_environment.get("REDIS_PORT", "6379")
    minio_port = root_environment.get("MINIO_PORT", "9000")
    postgres_user = root_environment.get("POSTGRES_USER", "truefox")
    postgres_password = root_environment.get("POSTGRES_PASSWORD", "local-postgres-only")
    postgres_database = root_environment.get("POSTGRES_DB", "truefox")
    minio_user = root_environment.get("MINIO_ROOT_USER", "truefox-local")
    minio_password = root_environment.get("MINIO_ROOT_PASSWORD", "local-minio-secret-only")
    return Settings(
        APP_ENV="test",
        DATABASE_URL=(
            f"postgresql+asyncpg://{postgres_user}:{postgres_password}"
            f"@127.0.0.1:{postgres_port}/{postgres_database}"
        ),
        REDIS_URL=f"redis://127.0.0.1:{redis_port}/0",
        S3_ENDPOINT=f"http://127.0.0.1:{minio_port}",
        S3_ACCESS_KEY=minio_user,
        S3_SECRET_KEY=minio_password,
        S3_BUCKET=root_environment.get("S3_BUCKET", "truefox-media"),
        S3_REGION=root_environment.get("S3_REGION", "us-east-1"),
    )


@pytest.mark.integration
@pytest.mark.asyncio
async def test_compose_dependencies_and_readiness() -> None:
    app = create_app(compose_settings())
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/health/ready")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
