"""Tests run against real PostgreSQL and MongoDB servers, in separate *_test databases."""

import json
import os
from collections.abc import Iterator
from typing import Any

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from psycopg import sql
from pymongo import WriteConcern
from pymongo.database import Database
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import REPO_ROOT, Settings, get_settings

# Point the application at the test databases before anything else reads the settings.
_base = Settings()
os.environ["APP_ENV"] = "test"
os.environ["ALLOWED_HOSTS"] = "testserver"
# Tests never use the real model, whatever .env says. They install a stand-in. The one exception is
# REAL_MODEL=1, which allows only test_assignment_cases.py and spends the real request budget.
REAL_MODEL = os.environ.get("REAL_MODEL") == "1"
if not REAL_MODEL:
    os.environ["LLM_PROVIDER"] = os.environ["LLM_API_KEY"] = ""
    os.environ["LLM_REQUESTS_PER_MINUTE"] = "10"
# Nor do they send traces, even if .env switches tracing on.
os.environ["LANGSMITH_TRACING"] = "false"
os.environ["LANGSMITH_API_KEY"] = ""
os.environ["POSTGRES_DB"] = f"{_base.postgres_db}_test"
os.environ["MONGODB_DB"] = f"{_base.mongodb_db}_test"
get_settings.cache_clear()

from app.agents import budget, model, reader  # noqa: E402
from app.core.slots import tomorrow  # noqa: E402
from app.database.mongo import get_mongo_client, get_mongo_database, initialise_collections  # noqa: E402
from app.database.postgres import get_engine, get_session_factory  # noqa: E402
from app.graph.workflow import close_workflow, setup_checkpoints  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models import Base  # noqa: E402
from app.rag import answer  # noqa: E402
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


_requests: list[dict[str, Any]] = []


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    if REAL_MODEL and any(item.path.name != "test_assignment_cases.py" for item in items):
        raise pytest.UsageError("REAL_MODEL=1 is only for tests/test_assignment_cases.py")


@pytest.fixture(autouse=True)
def real_model(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    """Count real requests in the real budget, wait for the limit per minute, and note them."""
    if not REAL_MODEL:
        return
    usage = get_mongo_client()[_base.mongodb_db][budget.MODEL_USAGE]
    usage = usage.with_options(write_concern=WriteConcern(w=1, j=True))
    monkeypatch.setattr(budget, "_usage", lambda: usage)
    monkeypatch.setattr(model, "MAX_WAIT_SECONDS", 61.0)
    ask = model.ask_model

    def noted(client: Any, messages: Any, answer_type: Any, purpose: str) -> Any:
        row = {"test": request.node.name, "purpose": purpose, "sent": messages[-1].content}
        _requests.append(row)
        try:
            result = ask(client, messages, answer_type, purpose)
        except model.ModelError as exc:
            row["error"] = str(exc)
            raise
        row["answer"] = result.model_dump(mode="json")
        return result

    monkeypatch.setattr(reader, "ask_model", noted)
    monkeypatch.setattr(answer, "ask_model", noted)


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(item: pytest.Item) -> Any:
    report = yield
    if REAL_MODEL and report.when == "call":
        asked = [row for row in _requests if row["test"] == item.name]
        row = {"test": item.name, "passed": report.passed, "model": asked}
        path = REPO_ROOT / "data" / "evaluation" / "results" / "assignment.json"
        rows = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
        rows = [old for old in rows if old["test"] != item.name] + [row]
        text = json.dumps(rows, ensure_ascii=False, indent=2)
        path.write_text(text + "\n", encoding="utf-8", newline="\n")
    return report
