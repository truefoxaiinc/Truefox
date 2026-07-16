from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager
from urllib.parse import urlparse

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError

from app.api.errors import (
    ApplicationError,
    application_error_handler,
    unexpected_error_handler,
    validation_error_handler,
)
from app.api.middleware.correlation import CorrelationIdMiddleware
from app.api.routers import health_router
from app.modules.tenancy.api import router as organization_router
from app.platform.configuration import Settings, get_settings
from app.platform.database import Database
from app.platform.messaging import RedisClient
from app.platform.storage import ObjectStorage
from app.platform.telemetry import configure_logging


def create_app(settings: Settings | None = None) -> FastAPI:
    configured = settings or get_settings()
    database_url = configured.DATABASE_URL.get_secret_value()
    redis_url = configured.REDIS_URL.get_secret_value()
    migration_url = (
        configured.MIGRATION_DATABASE_URL.get_secret_value()
        if configured.MIGRATION_DATABASE_URL
        else ""
    )
    sensitive_values = (
        database_url,
        migration_url,
        redis_url,
        urlparse(database_url).password or "",
        urlparse(migration_url).password or "",
        urlparse(redis_url).password or "",
        configured.S3_ACCESS_KEY.get_secret_value(),
        configured.S3_SECRET_KEY.get_secret_value(),
    )
    configure_logging(configured.LOG_LEVEL, configured.APP_ENV, sensitive_values)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        async with AsyncExitStack() as resources:
            database = Database(database_url)
            resources.push_async_callback(database.close)
            redis = RedisClient(redis_url)
            resources.push_async_callback(redis.close)
            storage = ObjectStorage(
                configured.S3_ENDPOINT,
                configured.S3_ACCESS_KEY.get_secret_value(),
                configured.S3_SECRET_KEY.get_secret_value(),
                configured.S3_BUCKET,
                configured.S3_REGION,
            )
            resources.callback(storage.close)
            await redis.connect()
            app.state.database = database
            app.state.redis = redis
            app.state.storage = storage
            yield

    docs_enabled = configured.APP_ENV != "production" or configured.DOCS_ENABLED
    app = FastAPI(
        title=configured.APP_NAME,
        version=configured.APP_VERSION,
        debug=configured.DEBUG,
        docs_url="/docs" if docs_enabled else None,
        redoc_url="/redoc" if docs_enabled else None,
        openapi_url="/openapi.json" if docs_enabled else None,
        lifespan=lifespan,
    )
    app.state.settings = configured
    app.add_middleware(CorrelationIdMiddleware)
    app.add_exception_handler(ApplicationError, application_error_handler)
    app.add_exception_handler(RequestValidationError, validation_error_handler)
    app.add_exception_handler(Exception, unexpected_error_handler)
    app.include_router(health_router)
    app.include_router(organization_router, prefix=configured.API_PREFIX)
    return app


app = create_app()
