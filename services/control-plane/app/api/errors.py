import logging

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel

logger = logging.getLogger(__name__)


class ProblemDetail(BaseModel):
    type: str
    title: str
    status: int
    detail: str
    instance: str | None
    correlation_id: str


class ApplicationError(Exception):
    def __init__(
        self, title: str, detail: str, status: int = 400, error_type: str = "about:blank"
    ) -> None:
        super().__init__(detail)
        self.title = title
        self.detail = detail
        self.status = status
        self.error_type = error_type


def _response(
    request: Request, status: int, title: str, detail: str, error_type: str = "about:blank"
) -> JSONResponse:
    problem = ProblemDetail(
        type=error_type,
        title=title,
        status=status,
        detail=detail,
        instance=str(request.url.path),
        correlation_id=request.state.correlation_id,
    )
    return JSONResponse(
        problem.model_dump(), status_code=status, media_type="application/problem+json"
    )


async def application_error_handler(request: Request, exc: Exception) -> JSONResponse:
    if not isinstance(exc, ApplicationError):
        return await unexpected_error_handler(request, exc)
    return _response(request, exc.status, exc.title, exc.detail, exc.error_type)


async def validation_error_handler(request: Request, exc: Exception) -> JSONResponse:
    if not isinstance(exc, RequestValidationError):
        return await unexpected_error_handler(request, exc)
    return _response(
        request, 422, "Request validation failed", "The request contains invalid data."
    )


async def unexpected_error_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled request exception")
    return _response(request, 500, "Internal server error", "An unexpected error occurred.")
