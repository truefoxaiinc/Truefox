from pathlib import Path

from dotenv import dotenv_values

from app.platform.configuration import Settings


def root_environment() -> dict[str, str | None]:
    return dict(dotenv_values(Path(__file__).parents[4] / ".env"))


def application_settings() -> Settings:
    environment = root_environment()
    port = environment.get("POSTGRES_PORT") or "5432"
    password = environment.get("POSTGRES_APP_PASSWORD") or "local-app-postgres-only"
    redis_port = environment.get("REDIS_PORT") or "6379"
    minio_port = environment.get("MINIO_PORT") or "9000"
    minio_user = environment.get("MINIO_ROOT_USER") or "truefox-local"
    minio_password = environment.get("MINIO_ROOT_PASSWORD") or "local-minio-secret-only"
    database = environment.get("POSTGRES_DB") or "truefox"
    return Settings(
        APP_ENV="test",
        DATABASE_URL=f"postgresql+asyncpg://truefox_app:{password}@127.0.0.1:{port}/{database}",
        MIGRATION_DATABASE_URL=admin_database_url(),
        REDIS_URL=f"redis://127.0.0.1:{redis_port}/0",
        S3_ENDPOINT=f"http://127.0.0.1:{minio_port}",
        S3_ACCESS_KEY=minio_user,
        S3_SECRET_KEY=minio_password,
        S3_BUCKET=environment.get("S3_BUCKET") or "truefox-media",
        S3_REGION=environment.get("S3_REGION") or "us-east-1",
    )


def admin_database_url() -> str:
    environment = root_environment()
    port = environment.get("POSTGRES_PORT") or "5432"
    user = environment.get("POSTGRES_USER") or "truefox"
    password = environment.get("POSTGRES_PASSWORD") or "local-postgres-only"
    database = environment.get("POSTGRES_DB") or "truefox"
    return f"postgresql+asyncpg://{user}:{password}@127.0.0.1:{port}/{database}"
