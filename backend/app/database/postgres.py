"""PostgreSQL engine and sessions."""

from collections.abc import Iterator
from functools import lru_cache

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings


@lru_cache
def get_engine() -> Engine:
    settings = get_settings()
    return create_engine(
        settings.postgres_url,
        pool_pre_ping=True,
        # Timestamps come back in the business time zone, so API clients need no conversion.
        connect_args={
            "connect_timeout": 3,
            "options": f"-c timezone={settings.business_timezone}",
        },
    )


@lru_cache
def get_session_factory() -> sessionmaker[Session]:
    return sessionmaker(get_engine(), expire_on_commit=False)


def get_session() -> Iterator[Session]:
    """FastAPI dependency: one session per request, rolled back unless the caller commits."""
    with get_session_factory()() as session:
        yield session


def ping_postgres() -> str:
    """Run a query and return the server version. Raises if PostgreSQL is unreachable."""
    with get_engine().connect() as connection:
        return str(connection.execute(text("SHOW server_version")).scalar_one())
