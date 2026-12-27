"""HTTP endpoints, including behaviour when a database is down."""

from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from pymongo.database import Database
from pymongo.errors import ServerSelectionTimeoutError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.slots import tomorrow
from app.models import Technician
from app.services.seeding import seed

TZ = ZoneInfo("Asia/Kolkata")


@pytest.fixture
def seeded(session: Session) -> None:
    seed(session, tomorrow(TZ), TZ)
    session.commit()


def test_liveness(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.headers["X-Request-ID"]


def test_readiness_reports_both_databases(
    client: TestClient, postgres: None, mongo: Database
) -> None:
    response = client.get("/health/ready")
    assert response.status_code == 200
    databases = response.json()["databases"]
    assert {name: database["status"] for name, database in databases.items()} == {
        "postgresql": "up",
        "mongodb": "up",
    }


def test_readiness_is_503_when_mongodb_is_down(
    client: TestClient, postgres: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    def unreachable() -> str:
        raise ServerSelectionTimeoutError("connection refused by secret-host")

    monkeypatch.setattr("app.services.health.ping_mongo", unreachable)
    response = client.get("/health/ready")
    assert response.status_code == 503
    assert response.json()["databases"]["postgresql"]["status"] == "up"
    assert response.json()["databases"]["mongodb"]["status"] == "down"
    assert "secret-host" not in response.text


def test_overview_defaults_to_tomorrow(client: TestClient, seeded: None) -> None:
    body = client.get("/api/v1/overview").json()
    assert body["date"] == tomorrow(TZ).isoformat()
    assert (body["visits"], body["technicians"], body["waiting"]) == (10, 3, 4)
    assert [(slot["booked"], slot["free"]) for slot in body["slots"]] == [
        (3, 0),
        (3, 0),
        (2, 1),
        (2, 1),
    ]


def test_schedule_lists_every_booking(client: TestClient, seeded: None) -> None:
    body = client.get("/api/v1/schedule").json()
    assert len(body["technicians"]) == 3
    assert len(body["allocations"]) == 10
    assert body["allocations"][0]["starts_at"] == f"{body['date']}T09:00:00+05:30"
    assert client.get("/api/v1/schedule?date=2030-01-15").json()["allocations"] == []


def test_customers_are_paged(client: TestClient, seeded: None) -> None:
    body = client.get("/api/v1/customers?limit=5&offset=10").json()
    assert body["total"] == 14
    assert len(body["items"]) == 4


def test_waiting_list_puts_high_priority_first(client: TestClient, seeded: None) -> None:
    body = client.get("/api/v1/waiting-list").json()
    assert [entry["priority"] for entry in body] == ["high", "normal", "normal", "normal"]
    joined = [entry["joined_at"] for entry in body[1:]]
    assert joined == sorted(joined)


def test_escalations_start_empty(client: TestClient, seeded: None) -> None:
    assert client.get("/api/v1/escalations").json() == []


def test_system_status_never_shows_secrets(client: TestClient, mongo: Database) -> None:
    body = client.get("/api/v1/system/status").json()
    assert body["llm_configured"] is False
    assert set(body["mongo_documents"].values()) == {0}
    assert not any("key" in name or "password" in name for name in body)


@pytest.mark.parametrize(
    ("path", "status", "code"),
    [
        ("/nope", 404, "not_found"),
        ("/api/v1/customers?limit=0", 422, "invalid_request"),
        ("/api/v1/customers?offset=99999999999999999999", 422, "invalid_request"),
        ("/api/v1/schedule?date=garbage", 422, "invalid_request"),
        ("/api/v1/schedule?date=9999-12-31", 422, "invalid_request"),
    ],
)
def test_bad_requests_share_one_error_shape(
    client: TestClient, path: str, status: int, code: str
) -> None:
    response = client.get(path)
    assert response.status_code == status
    assert response.json()["error"]["code"] == code


def test_wrong_method_keeps_the_allow_header(client: TestClient) -> None:
    response = client.post("/api/v1/customers")
    assert response.status_code == 405
    assert response.headers["Allow"] == "GET"


def test_inactive_technician_is_never_counted_as_free(
    client: TestClient, session: Session, seeded: None
) -> None:
    query = select(Technician).where(Technician.employee_code == "TECH-01")
    session.scalars(query).one().is_active = False
    session.commit()
    body = client.get("/api/v1/overview").json()
    assert [(slot["booked"], slot["free"]) for slot in body["slots"]] == [
        (3, 0),
        (3, 0),
        (2, 1),
        (2, 1),
    ]
