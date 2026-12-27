"""Simulated calls, the agents behind them, and human decisions."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Query, status

from app.api.deps import SessionDep, SettingsDep
from app.schemas.calls import (
    AgentDecisionOut,
    AgentStatusOut,
    CallOut,
    ConversationOut,
    NoteIn,
    OperatorDecisionIn,
    ProcessIn,
    ProcessOut,
    ReplyIn,
    RunOut,
    SimulateCallIn,
)
from app.schemas.dashboard import NoteOut
from app.services import activity, calls, reviews

router = APIRouter(prefix="/api/v1", tags=["calls and agents"])

LimitQuery = Annotated[int, Query(ge=1, le=200)]


@router.post("/calls/simulate", status_code=status.HTTP_201_CREATED)
def simulate_call(body: SimulateCallIn) -> CallOut:
    """Call a customer about tomorrow's visit. This is a simulation: no phone rings.

    Send `responses` to play a whole call at once, or answer step by step with `/respond`.
    """
    return calls.simulate_call(body)


@router.post("/calls/{call_id}/respond")
def respond(call_id: uuid.UUID, body: ReplyIn) -> CallOut:
    """Send what the customer does next: a key, free text, no answer, or hanging up."""
    return calls.respond(call_id, body)


@router.post("/calls/{call_id}/continue")
def continue_call(call_id: uuid.UUID) -> CallOut:
    """Return to an open call, and finish any step that a failure interrupted."""
    return calls.continue_call(call_id)


@router.post("/agents/process")
def process_message(body: ProcessIn) -> ProcessOut:
    """Try one message: what is extracted, and what would be decided. Nothing is saved."""
    return calls.process_message(body)


@router.get("/agents/status")
def agent_status(settings: SettingsDep) -> AgentStatusOut:
    return activity.get_agent_status(settings)


@router.get("/agents/runs/{run_id}")
def agent_run(run_id: uuid.UUID) -> RunOut:
    """The saved state of a run and every graph step that ran. A run has the id of its call."""
    return calls.get_run(run_id)


@router.get("/agents/decisions")
def agent_decisions(session: SessionDep, limit: LimitQuery = 100) -> list[AgentDecisionOut]:
    return activity.list_decisions(session, limit)


@router.post("/escalations/{escalation_id}/notes", status_code=status.HTTP_201_CREATED)
def add_note(escalation_id: uuid.UUID, body: NoteIn, session: SessionDep) -> NoteOut:
    """Add an executive's note to a case. It is never read to the customer."""
    note = reviews.add_note(session, escalation_id, body)
    result = NoteOut.model_validate(note)
    session.commit()
    return result


@router.get("/conversations")
def conversations(
    session: SessionDep, limit: LimitQuery = 50, active: bool = False
) -> list[ConversationOut]:
    """The latest calls. With `active`, only those that wait for the customer."""
    return activity.list_conversations(session, limit, active=active)


@router.post("/escalations/{escalation_id}/resolve")
def resolve_escalation(escalation_id: uuid.UUID, body: OperatorDecisionIn) -> CallOut:
    """Give the executive's decision to the paused graph, which calls the customer back."""
    return calls.resolve_escalation(escalation_id, body)
