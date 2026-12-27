"""MongoDB client, collection definitions and idempotent setup."""

from functools import lru_cache
from typing import Any

import structlog
from pymongo import ASCENDING, DESCENDING, IndexModel, MongoClient
from pymongo.database import Database

from app.core.config import get_settings

Document = dict[str, Any]

logger = structlog.get_logger(__name__)

CALL_TRANSCRIPTS = "call_transcripts"
EXTRACTED_CUSTOMER_DETAILS = "extracted_customer_details"
AGENT_DECISION_LOGS = "agent_decision_logs"
RAG_INTERACTION_LOGS = "rag_interaction_logs"

# PostgreSQL ids are stored as strings, so they are readable in exported JSON.
_ID: Document = {"bsonType": "string", "minLength": 36, "maxLength": 36}
_OPTIONAL_ID: Document = {"bsonType": ["string", "null"]}
_TEXT: Document = {"bsonType": "string", "minLength": 1}
_DATE: Document = {"bsonType": "date"}


def _schema(required: list[str], properties: Document) -> Document:
    """Check the fields other code relies on, and leave everything else free to vary."""
    return {
        "$jsonSchema": {
            "bsonType": "object",
            "required": ["call_session_id", "customer_id", "created_at", *required],
            "properties": {
                "call_session_id": _ID,
                "customer_id": _ID,
                "visit_id": _OPTIONAL_ID,
                "created_at": _DATE,
                **properties,
            },
        }
    }


VALIDATORS: dict[str, Document] = {
    CALL_TRANSCRIPTS: _schema(
        ["channel", "turns"],
        {
            "channel": {"enum": ["simulation", "telephony"]},
            "turns": {
                "bsonType": "array",
                "items": {
                    "bsonType": "object",
                    "required": ["speaker", "text", "at"],
                    "properties": {
                        "speaker": {"enum": ["agent", "customer", "system"]},
                        "text": {"bsonType": "string"},
                        "at": _DATE,
                    },
                },
            },
        },
    ),
    EXTRACTED_CUSTOMER_DETAILS: _schema(
        ["source_text", "extracted"],
        {"source_text": _TEXT, "extracted": {"bsonType": "object"}},
    ),
    AGENT_DECISION_LOGS: _schema(
        ["agent", "decision", "reason", "sent_to_human"],
        {
            "agent": {"enum": ["calling", "detail", "decision"]},
            "decision": _TEXT,
            "reason": _TEXT,
            "sent_to_human": {"bsonType": "bool"},
        },
    ),
    RAG_INTERACTION_LOGS: _schema(
        ["question", "answered"],
        {
            "question": _TEXT,
            "answered": {"bsonType": "bool"},
            "answer": {"bsonType": ["string", "null"]},
        },
    ),
}

INDEXES: dict[str, list[IndexModel]] = {
    CALL_TRANSCRIPTS: [
        IndexModel([("call_session_id", ASCENDING)], unique=True),
        IndexModel([("visit_id", ASCENDING), ("created_at", DESCENDING)]),
        IndexModel([("created_at", DESCENDING)]),
        # A visit can have many calls, but only one in progress
        IndexModel(
            [("visit_id", ASCENDING)],
            name="one_call_in_progress",
            unique=True,
            partialFilterExpression={"status": "in_progress"},
        ),
    ],
    EXTRACTED_CUSTOMER_DETAILS: [
        IndexModel([("call_session_id", ASCENDING)]),
        IndexModel([("visit_id", ASCENDING), ("created_at", DESCENDING)]),
    ],
    AGENT_DECISION_LOGS: [
        IndexModel([("call_session_id", ASCENDING), ("created_at", ASCENDING)]),
        IndexModel([("visit_id", ASCENDING), ("created_at", DESCENDING)]),
        IndexModel([("sent_to_human", ASCENDING), ("created_at", DESCENDING)]),
    ],
    RAG_INTERACTION_LOGS: [
        IndexModel([("call_session_id", ASCENDING)]),
        IndexModel([("answered", ASCENDING), ("created_at", DESCENDING)]),
    ],
}

COLLECTIONS: tuple[str, ...] = tuple(VALIDATORS)


@lru_cache
def get_mongo_client() -> MongoClient[Document]:
    return MongoClient(
        get_settings().mongodb_uri.get_secret_value(),
        serverSelectionTimeoutMS=3000,
        # Like PostgreSQL, return times in the business time zone.
        tz_aware=True,
        tzinfo=get_settings().tz,
    )


def get_mongo_database() -> Database[Document]:
    return get_mongo_client()[get_settings().mongodb_db]


def ping_mongo() -> str:
    """Run an authenticated command and return the server version. Raises if unreachable."""
    database = get_mongo_database()
    # "ping" succeeds without signing in, so list collections to prove the credentials work.
    database.list_collection_names()
    return str(database.client.server_info()["version"])


def initialise_collections(database: Database[Document]) -> None:
    """Create or update every collection, validator and index. Safe to run repeatedly."""
    existing = set(database.list_collection_names())
    for name, validator in VALIDATORS.items():
        if name in existing:
            database.command("collMod", name, validator=validator, validationLevel="strict")
        else:
            database.create_collection(name, validator=validator)
        database[name].create_indexes(INDEXES[name])
        logger.info("mongo_collection_ready", collection=name, created=name not in existing)
