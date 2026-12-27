"""Give each request an id, log it once, and hide unexpected errors from the caller."""

import time
import uuid

import structlog
from fastapi import Request, Response
from starlette.middleware.base import RequestResponseEndpoint

from app.api.errors import error_response

logger = structlog.get_logger("app.request")


async def log_requests(request: Request, call_next: RequestResponseEndpoint) -> Response:
    request_id = uuid.uuid4().hex
    structlog.contextvars.clear_contextvars()
    structlog.contextvars.bind_contextvars(request_id=request_id)
    started = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        logger.exception("unhandled_error", method=request.method, path=request.url.path)
        response = error_response(500, "internal_error", f"Unexpected error. Request {request_id}.")
    response.headers["X-Request-ID"] = request_id
    logger.info(
        "request",
        method=request.method,
        path=request.url.path,
        status=response.status_code,
        duration_ms=round((time.perf_counter() - started) * 1000, 1),
    )
    return response
