import asyncio
from collections.abc import Awaitable, Callable
from typing import Literal

from fastapi import APIRouter, Request, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel

router = APIRouter(prefix="/health", tags=["health"])


class LiveResponse(BaseModel):
    status: Literal["ok"] = "ok"
    service: Literal["control-plane"] = "control-plane"
    version: str


class DependencyStatus(BaseModel):
    postgresql: Literal["ready", "unavailable"]
    redis: Literal["ready", "unavailable"]
    object_storage: Literal["ready", "unavailable"]


class ReadyResponse(BaseModel):
    status: Literal["ok", "unavailable"]
    dependencies: DependencyStatus


@router.get("/live", response_model=LiveResponse)
async def live(request: Request) -> LiveResponse:
    return LiveResponse(version=request.app.state.settings.APP_VERSION)


@router.get("/ready", response_model=ReadyResponse)
async def ready(request: Request) -> ReadyResponse | JSONResponse:
    timeout = request.app.state.settings.DEPENDENCY_TIMEOUT_SECONDS
    database_ok, redis_ok, storage_ok = await asyncio.gather(
        _bounded_check(request.app.state.database.ping, timeout),
        _bounded_check(request.app.state.redis.ping, timeout),
        _bounded_check(lambda: asyncio.to_thread(request.app.state.storage.bucket_exists), timeout),
    )
    dependencies = DependencyStatus(
        postgresql="ready" if database_ok else "unavailable",
        redis="ready" if redis_ok else "unavailable",
        object_storage="ready" if storage_ok else "unavailable",
    )
    response = ReadyResponse(
        status="ok" if all((database_ok, redis_ok, storage_ok)) else "unavailable",
        dependencies=dependencies,
    )
    if response.status == "unavailable":
        return JSONResponse(response.model_dump(), status_code=status.HTTP_503_SERVICE_UNAVAILABLE)
    return response


async def _bounded_check(check: Callable[[], Awaitable[bool]], deadline_seconds: float) -> bool:
    try:
        async with asyncio.timeout(deadline_seconds):
            return await check()
    except Exception:
        return False
