"""Save what happens in a call.

A graph step can run twice, if it is retried or the process stops before LangGraph saves its
progress. Every write here therefore has a fixed key, and repeating it changes nothing.
"""

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.enums import CallOutcome
from app.database.mongo import (
    AGENT_DECISION_LOGS,
    CALL_TRANSCRIPTS,
    EXTRACTED_CUSTOMER_DETAILS,
    RAG_INTERACTION_LOGS,
    Document,
    get_mongo_database,
)
from app.graph.state import CallState
from app.models import CallResponse, Customer, DoNotCallEntry


def save_response(
    session: Session,
    state: CallState,
    sequence: int,
    outcome: CallOutcome,
    *,
    key_pressed: str | None = None,
    reply_text: str | None = None,
) -> None:
    session.execute(
        insert(CallResponse)
        .values(
            visit_id=uuid.UUID(state["visit_id"]),
            call_session_id=uuid.UUID(state["call_session_id"]),
            sequence=sequence,
            outcome=outcome,
            key_pressed=key_pressed,
            reply_text=reply_text,
        )
        .on_conflict_do_nothing(index_elements=["call_session_id", "sequence"])
    )


def count_unanswered_calls(session: Session, visit_id: uuid.UUID) -> int:
    query = select(func.count()).where(
        CallResponse.visit_id == visit_id, CallResponse.outcome == CallOutcome.NO_ANSWER
    )
    return session.scalar(query) or 0


def is_do_not_call(session: Session, customer: Customer) -> bool:
    query = select(DoNotCallEntry.id).where(DoNotCallEntry.phone_number == customer.phone_number)
    return session.scalar(query) is not None


def opted_out_numbers(session: Session, phone_numbers: set[str]) -> set[str]:
    query = select(DoNotCallEntry.phone_number).where(
        DoNotCallEntry.phone_number.in_(phone_numbers)
    )
    return set(session.scalars(query))


def add_do_not_call(session: Session, customer: Customer, reason: str) -> None:
    session.execute(
        insert(DoNotCallEntry)
        .values(phone_number=customer.phone_number, customer_id=customer.id, reason=reason)
        .on_conflict_do_nothing(index_elements=["phone_number"])
    )


def log_decision(
    state: CallState,
    step: str,
    *,
    agent: str,
    decision: str,
    reason: str,
    method: str = "rules",
    sent_to_human: bool = False,
    **extra: Any,
) -> None:
    """Record one agent choice with its one-line reason. step is unique within the call."""
    document = {
        **_identity(state),
        "agent": agent,
        "decision": decision,
        "reason": reason,
        "method": method,
        "sent_to_human": sent_to_human,
        **extra,
    }
    _insert_once(AGENT_DECISION_LOGS, f"{state['call_session_id']}:{step}", document)


def save_extraction(
    state: CallState,
    sequence: int,
    source_text: str,
    extracted: Document,
    method: str,
    **extra: Any,
) -> None:
    document = {
        **_identity(state),
        "source_text": source_text,
        "extracted": extracted,
        "method": method,
        **extra,
    }
    _insert_once(EXTRACTED_CUSTOMER_DETAILS, f"{state['call_session_id']}:{sequence}", document)


def find_extraction(key: str) -> Document | None:
    """A reply that was already read, when a step runs twice."""
    query = {"_id": key, "reading": {"$exists": True}}
    return get_mongo_database()[EXTRACTED_CUSTOMER_DETAILS].find_one(query)


def find_question(key: str) -> Document | None:
    return get_mongo_database()[RAG_INTERACTION_LOGS].find_one({"_id": key})


def save_question(key: str, state: CallState, question: str, **details: Any) -> Document:
    """Record a question, and what was or was not answered from the approved list."""
    document = {**_identity(state), "question": question, **details}
    _insert_once(RAG_INTERACTION_LOGS, key, document)
    return document


def open_transcript(state: CallState) -> None:
    """Reserve the visit for this call. A unique index refuses a second call in progress."""
    get_mongo_database()[CALL_TRANSCRIPTS].insert_one(
        {
            **_identity(state),
            "channel": "simulation",
            "status": "in_progress",
            "turns": [],
            "created_at": datetime.now(UTC),
        }
    )


def open_calls() -> list[Document]:
    """Id and status of every call that is not over, as MongoDB knows it."""
    unfinished = {"status": {"$in": ["in_progress", "waiting_for_human", "calling_back"]}}
    fields = {"call_session_id": 1, "status": 1}
    return list(get_mongo_database()[CALL_TRANSCRIPTS].find(unfinished, fields))


def call_in_progress(visit_id: uuid.UUID) -> str | None:
    """The id of the call that holds the reservation of this visit."""
    query = {"visit_id": str(visit_id), "status": "in_progress"}
    document = get_mongo_database()[CALL_TRANSCRIPTS].find_one(query)
    return document["call_session_id"] if document else None


def discard_transcript(call_session_id: str) -> None:
    get_mongo_database()[CALL_TRANSCRIPTS].delete_one({"call_session_id": call_session_id})


def save_transcript(state: CallState) -> None:
    """Store the conversation so far. The latest version replaces the previous one."""
    turns = [
        {**turn, "at": datetime.fromisoformat(turn["at"])}
        for turn in state.get("conversation_history", [])
    ]
    get_mongo_database()[CALL_TRANSCRIPTS].update_one(
        {"call_session_id": state["call_session_id"]},
        {
            "$set": {
                "status": state["call_status"],
                "customer_choice": state.get("customer_choice"),
                "turns": turns,
                "updated_at": datetime.now(UTC),
            }
        },
    )


def _identity(state: CallState) -> Document:
    return {
        "call_session_id": state["call_session_id"],
        "customer_id": state["customer_id"],
        "visit_id": state["visit_id"],
    }


def _insert_once(collection: str, key: str, document: Document) -> None:
    get_mongo_database()[collection].update_one(
        {"_id": key}, {"$setOnInsert": {**document, "created_at": datetime.now(UTC)}}, upsert=True
    )
