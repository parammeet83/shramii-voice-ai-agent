"""FastAPI application."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware

from app.api.errors import register_error_handlers
from app.api.middleware import log_requests
from app.api.routes import dashboard, health
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.database.mongo import get_mongo_client
from app.database.postgres import get_engine
from app.services.health import check_databases

logger = structlog.get_logger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    # Report a missing database but keep running, so /health/ready can say what is wrong.
    readiness = await run_in_threadpool(check_databases)
    logger.info(
        "startup",
        status=readiness.status,
        databases={name: database.status for name, database in readiness.databases.items()},
        llm_configured=get_settings().llm_configured,
    )
    yield
    get_engine().dispose()
    get_mongo_client().close()


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings)
    app = FastAPI(title="Shramii AI API", version="0.1.0", lifespan=lifespan)
    app.middleware("http")(log_requests)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    register_error_handlers(app)
    app.include_router(health.router)
    app.include_router(dashboard.router)
    return app


app = create_app()
