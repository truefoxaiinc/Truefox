from functools import lru_cache
from typing import Literal, Self

from pydantic import Field, PositiveFloat, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore", case_sensitive=True
    )

    APP_NAME: str = "TrueFox AI Security Intelligence Platform"
    APP_ENV: Literal["development", "test", "staging", "production"] = "development"
    APP_VERSION: str = "0.1.0"
    DEBUG: bool = False
    API_PREFIX: str = "/api/v1"
    LOG_LEVEL: str = "INFO"
    DOCS_ENABLED: bool = False
    DEPENDENCY_TIMEOUT_SECONDS: PositiveFloat = 3.0
    DATABASE_URL: SecretStr = Field(
        default=SecretStr("postgresql+asyncpg://truefox:local-only@localhost:5432/truefox")
    )
    MIGRATION_DATABASE_URL: SecretStr | None = None
    RLS_CONTEXT_SECRET: SecretStr = Field(default=SecretStr("local-rls-context-development-only"))
    REDIS_URL: SecretStr = Field(default=SecretStr("redis://localhost:6379/0"))
    S3_ENDPOINT: str = "http://localhost:9000"
    S3_ACCESS_KEY: SecretStr = Field(default=SecretStr("truefox-local"))
    S3_SECRET_KEY: SecretStr = Field(default=SecretStr("local-development-only"))
    S3_BUCKET: str = "truefox-media"
    S3_REGION: str = "us-east-1"

    @model_validator(mode="after")
    def validate_environment(self) -> Self:
        if self.APP_ENV == "production":
            if self.DEBUG:
                raise ValueError("DEBUG must be disabled in production")
            forbidden = {
                "local-only",
                "local-app-postgres-only",
                "local-development-only",
                "truefox-local",
                "changeme",
            }
            secrets = (
                self.DATABASE_URL.get_secret_value(),
                self.REDIS_URL.get_secret_value(),
                self.S3_ACCESS_KEY.get_secret_value(),
                self.S3_SECRET_KEY.get_secret_value(),
                self.RLS_CONTEXT_SECRET.get_secret_value(),
            )
            if any(not value or any(marker in value for marker in forbidden) for value in secrets):
                raise ValueError(
                    "production requires explicitly configured non-development secrets"
                )
            endpoints = (
                self.DATABASE_URL.get_secret_value(),
                self.REDIS_URL.get_secret_value(),
                self.S3_ENDPOINT,
            )
            if any("localhost" in value or "127.0.0.1" in value for value in endpoints):
                raise ValueError("production requires explicitly configured non-local endpoints")
        if not self.API_PREFIX.startswith("/"):
            raise ValueError("API_PREFIX must begin with /")
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
