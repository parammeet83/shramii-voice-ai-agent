"""A tester's view of the application, shared by the call and review tests."""

import uuid
from typing import Any

from fastapi.testclient import TestClient
from pymongo.database import Database
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.enums import CallOutcome
from app.models import CallResponse, HumanEscalation, Visit
from app.services.scheduling import get_booking

Json = dict[str, Any]

NO_ANSWER = {"type": "no_answer"}
HANG_UP = {"type": "hang_up"}


def key(value: str) -> Json:
    return {"type": "key", "value": value}


def says(value: str) -> Json:
    return {"type": "text", "value": value}


class Desk:
    """The demo data and the API, as a tester would use them."""

    def __init__(self, client: TestClient, session: Session, mongo: Database) -> None:
        self.client, self.session, self.mongo = client, session, mongo

    def visit(self, reference: str) -> Visit:
        self.session.expire_all()
        return self.session.scalars(select(Visit).where(Visit.reference == reference)).one()

    def call(self, reference: str, *responses: Json) -> Json:
        body = {"visit_id": str(self.visit(reference).id), "responses": list(responses)}
        response = self.client.post("/api/v1/calls/simulate", json=body)
        assert response.status_code == 201, response.text
        result: Json = response.json()
        return result

    def respond(self, call: Json, response: Json) -> Any:
        return self.client.post(f"/api/v1/calls/{call['call_id']}/respond", json=response)

    def resolve(self, call: Json, **answer: Any) -> Any:
        body = {"operator": "Asha", "notes": "Checked", "agreed": True, **answer}
        return self.client.post(f"/api/v1/escalations/{call['escalation_id']}/resolve", json=body)

    def executive(self, call: Json, **answer: Any) -> Any:
        """The executive decides, and the agent calls the customer back about it."""
        return self.resolve(call, agreed=False, **answer)

    def outcomes(self, call: Json) -> list[tuple[CallOutcome, str | None]]:
        rows = self.session.execute(
            select(CallResponse.outcome, CallResponse.key_pressed)
            .where(CallResponse.call_session_id == uuid.UUID(call["call_id"]))
            .order_by(CallResponse.sequence)
        )
        return [(outcome, pressed) for outcome, pressed in rows]

    def case(self, call: Json) -> HumanEscalation:
        self.session.expire_all()
        return self.session.get_one(HumanEscalation, uuid.UUID(call["escalation_id"]))

    def booked_slot(self, reference: str) -> tuple[str, int] | None:
        booking = get_booking(self.session, self.visit(reference).id)
        return (str(booking.technician_id), booking.starts_at.hour) if booking else None


def kinds(call: Json) -> list[str]:
    return [decision["decision"] for decision in call["decisions"]]
