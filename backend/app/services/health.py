"""Live connectivity checks for both databases."""

import time
from collections.abc import Callable

import structlog
from pymongo.errors import PyMongoError
from sqlalchemy.exc import SQLAlchemyError

from app.database.mongo import ping_mongo
from app.database.postgres import ping_postgres
from app.schemas.health import DatabaseHealth, ReadinessOut

logger = structlog.get_logger(__name__)


def check_databases() -> ReadinessOut:
    databases = {
        "postgresql": _check("postgresql", ping_postgres),
        "mongodb": _check("mongodb", ping_mongo),
    }
    ready = all(database.status == "up" for database in databases.values())
    return ReadinessOut(status="ready" if ready else "degraded", databases=databases)


def _check(name: str, ping: Callable[[], str]) -> DatabaseHealth:
    started = time.perf_counter()
    try:
        version = ping()
    except (SQLAlchemyError, PyMongoError) as exc:
        # The full message can contain host and user names, so it goes to the log only.
        logger.warning("database_unavailable", database=name, error=str(exc))
        return DatabaseHealth(status="down", error=type(exc).__name__)
    latency_ms = round((time.perf_counter() - started) * 1000, 1)
    return DatabaseHealth(status="up", version=version, latency_ms=latency_ms)
