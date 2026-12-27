"""Turn exceptions into one consistent JSON shape: {"error": {"code", "message"}}."""

from http import HTTPStatus

import structlog
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from psycopg import OperationalError as PsycopgOperationalError
from pymongo.errors import ConnectionFailure
from sqlalchemy.exc import OperationalError
from starlette.exceptions import HTTPException

from app.core.errors import ShramiiError

logger = structlog.get_logger(__name__)


def error_response(status_code: int, code: str, message: str) -> JSONResponse:
    return JSONResponse({"error": {"code": code, "message": message}}, status_code=status_code)


async def _domain_error(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, ShramiiError)
    return error_response(exc.status_code, exc.code, exc.message)


async def _http_error(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, HTTPException)
    code = HTTPStatus(exc.status_code).name.lower()
    response = error_response(exc.status_code, code, str(exc.detail))
    response.headers.update(exc.headers or {})
    return response


async def _invalid_request(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)
    problems = [
        f"{'.'.join(str(part) for part in error['loc'])}: {error['msg']}" for error in exc.errors()
    ]
    return error_response(422, "invalid_request", "; ".join(problems))


async def _database_unavailable(_: Request, exc: Exception) -> JSONResponse:
    logger.error("database_unavailable", error=str(exc))
    return error_response(
        503, "database_unavailable", "A database is not reachable. Check /health/ready."
    )


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(ShramiiError, _domain_error)
    app.add_exception_handler(HTTPException, _http_error)
    app.add_exception_handler(RequestValidationError, _invalid_request)
    app.add_exception_handler(OperationalError, _database_unavailable)
    # LangGraph uses psycopg directly, without SQLAlchemy.
    app.add_exception_handler(PsycopgOperationalError, _database_unavailable)
    app.add_exception_handler(ConnectionFailure, _database_unavailable)
