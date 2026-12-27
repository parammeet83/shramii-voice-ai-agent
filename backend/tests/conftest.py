"""Tests run against real PostgreSQL and MongoDB servers, in separate *_test databases."""

import os
from collections.abc import Iterator

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from psycopg import sql
from pymongo.database import Database
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import REPO_ROOT, Settings, get_settings

# Point the application at the test databases before anything else reads the settings.
_base = Settings()
os.environ["APP_ENV"] = "test"
os.environ["ALLOWED_HOSTS"] = "testserver"
# Tests never use the real model, whatever .env says. They install a stand-in.
os.environ["LLM_PROVIDER"] = os.environ["LLM_API_KEY"] = ""
os.environ["LLM_REQUESTS_PER_MINUTE"] = "10"
os.environ["POSTGRES_DB"] = f"{_base.postgres_db}_test"
os.environ["MONGODB_DB"] = f"{_base.mongodb_db}_test"
get_settings.cache_clear()

from app.core.slots import tomorrow  # noqa: E402
from app.database.mongo import get_mongo_client, get_mongo_database, initialise_collections  # noqa: E402
from app.database.postgres import get_engine, get_session_factory  # noqa: E402
from app.graph.workflow import close_workflow, setup_checkpoints  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models import Base  # noqa: E402
from app.services.seeding import seed  # noqa: E402
from tests.helpers import Desk  # noqa: E402


@pytest.fixture(scope="session")
def postgres() -> Iterator[None]:
    name = get_settings().postgres_db
    assert name.endswith("_test")
    with psycopg.connect(
        host=_base.postgres_host,
        port=_base.postgres_port,
        user=_base.postgres_user,
        password=_base.postgres_password.get_secret_value(),
        dbname=_base.postgres_db,
        autocommit=True,
        connect_timeout=3,
    ) as connection:
        identifier = sql.Identifier(name)
        connection.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(identifier))
        connection.execute(sql.SQL("CREATE DATABASE {}").format(identifier))
        command.upgrade(Config(REPO_ROOT / "backend" / "alembic.ini"), "head")
        setup_checkpoints()
        yield
        close_workflow()
        get_engine().dispose()
        connection.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(identifier))


@pytest.fixture
def session(postgres: None) -> Iterator[Session]:
    """A session on empty tables. Tests may commit."""
    tables = ", ".join(Base.metadata.tables)
    with get_engine().begin() as connection:
        connection.execute(text(f"TRUNCATE {tables} CASCADE"))
    with get_session_factory()() as session:
        yield session


@pytest.fixture
def mongo() -> Iterator[Database]:
    database = get_mongo_database()
    assert database.name.endswith("_test")
    get_mongo_client().drop_database(database.name)
    initialise_collections(database)
    yield database
    get_mongo_client().drop_database(database.name)


@pytest.fixture
def client() -> TestClient:
    # Without a "with" block the lifespan does not run, so shared connections stay open.
    return TestClient(create_app())


@pytest.fixture
def desk(client: TestClient, session: Session, mongo: Database) -> Desk:
    seed(session, tomorrow(get_settings().tz), get_settings().tz)
    session.commit()
    return Desk(client, session, mongo)
