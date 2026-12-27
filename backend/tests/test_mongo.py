"""MongoDB setup and document validation."""

import uuid
from datetime import UTC, datetime

import pytest
from pymongo.database import Database
from pymongo.errors import WriteError

from app.database.mongo import AGENT_DECISION_LOGS, COLLECTIONS, initialise_collections


def decision(**changes: object) -> dict[str, object]:
    return {
        "call_session_id": str(uuid.uuid4()),
        "customer_id": str(uuid.uuid4()),
        "visit_id": None,
        "created_at": datetime.now(UTC),
        "agent": "decision",
        "decision": "escalate",
        "reason": "Customer reported a burning smell",
        "sent_to_human": True,
        **changes,
    }


def test_setup_is_repeatable(mongo: Database) -> None:
    initialise_collections(mongo)
    assert set(mongo.list_collection_names()) == set(COLLECTIONS)
    assert len(mongo[AGENT_DECISION_LOGS].index_information()) == 4


def test_valid_document_is_found_by_the_human_handoff_query(mongo: Database) -> None:
    logs = mongo[AGENT_DECISION_LOGS]
    logs.insert_many([decision(), decision(sent_to_human=False)])
    assert logs.count_documents({"sent_to_human": True}) == 1


def test_document_without_a_reason_is_rejected(mongo: Database) -> None:
    document = decision()
    del document["reason"]
    with pytest.raises(WriteError):
        mongo[AGENT_DECISION_LOGS].insert_one(document)
