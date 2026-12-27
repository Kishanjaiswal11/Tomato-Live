import logging
from collections.abc import Mapping

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from redis.exceptions import RedisError
from sqlalchemy.exc import InterfaceError, OperationalError, TimeoutError
from starlette.exceptions import HTTPException

logger = logging.getLogger("uvicorn.error")


class ServiceError(Exception):
    def __init__(
        self, status: int, code: str, message: str, *, retry_after: int | None = None
    ) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.retry_after = retry_after


def unauthorized() -> ServiceError:
    return ServiceError(401, "unauthorized", "Valid credentials required")


def require(condition: bool) -> None:
    if not condition:
        raise ServiceError(403, "forbidden", "Access denied")


def error(
    status: int, code: str, message: str, headers: Mapping[str, str] | None = None
) -> JSONResponse:
    return JSONResponse(
        {"error": {"code": code, "message": message}},
        status_code=status,
        headers=headers,
    )


def install_handlers(app: FastAPI) -> None:
    @app.exception_handler(ServiceError)
    async def service_error(_: Request, exc: ServiceError) -> JSONResponse:
        headers = {"WWW-Authenticate": "Bearer"} if exc.status == 401 else None
        if exc.retry_after is not None:
            headers = {"Retry-After": str(exc.retry_after)}
        return error(exc.status, exc.code, str(exc), headers)

    @app.exception_handler(RequestValidationError)
    async def validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        issue = exc.errors()[0]
        field = ".".join(map(str, issue["loc"]))
        return error(422, "validation_error", f"{field} {issue['msg']}")

    @app.exception_handler(HTTPException)
    async def http_error(_: Request, exc: HTTPException) -> JSONResponse:
        return error(exc.status_code, f"http_{exc.status_code}", str(exc.detail), exc.headers)

    async def unavailable(_: Request, exc: Exception) -> JSONResponse:
        logger.warning("Database unavailable (%s)", type(exc).__name__)
        return error(503, "unavailable", "Database temporarily unavailable")

    for failure in (InterfaceError, OperationalError, TimeoutError, RedisError):
        app.add_exception_handler(failure, unavailable)

    @app.exception_handler(Exception)
    async def unexpected(_: Request, exc: Exception) -> JSONResponse:
        logger.error("Unexpected application error (%s)", type(exc).__name__)
        return error(500, "internal_error", "Internal server error")
