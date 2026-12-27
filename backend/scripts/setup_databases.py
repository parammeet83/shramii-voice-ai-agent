"""Prepare both databases: migrations, LangGraph's tables, MongoDB collections and demo data.

    python -m scripts.setup_databases             add whatever is missing
    python -m scripts.setup_databases --reset     put the demo data back to its starting state

Safe to run repeatedly. --reset deletes the demo customers' calls, escalations and documents.
"""

import argparse

import structlog
from alembic import command
from alembic.config import Config

from app.core.config import REPO_ROOT, get_settings
from app.core.logging import configure_logging
from app.core.slots import tomorrow
from app.database.mongo import (
    CALL_TRANSCRIPTS,
    COLLECTIONS,
    get_mongo_database,
    initialise_collections,
)
from app.database.postgres import get_session_factory
from app.graph.workflow import close_workflow, get_checkpointer, setup_checkpoints
from app.services.seeding import clear_demo_activity, seed

logger = structlog.get_logger("setup_databases")


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepare both databases")
    parser.add_argument("--reset", action="store_true", help="restore the demo starting state")
    args = parser.parse_args()

    settings = get_settings()
    configure_logging(settings)
    if args.reset and settings.app_env == "production":
        raise SystemExit("--reset is not allowed when APP_ENV=production")

    command.upgrade(Config(REPO_ROOT / "backend" / "alembic.ini"), "head")
    setup_checkpoints()
    mongo = get_mongo_database()
    initialise_collections(mongo)

    day = tomorrow(settings.tz)
    with get_session_factory().begin() as session:
        cleared = clear_demo_activity(session) if args.reset else []
        result = seed(session, day, settings.tz)

    if cleared:
        customer_ids = [str(customer_id) for customer_id in cleared]
        query = {"customer_id": {"$in": customer_ids}}
        for call_id in mongo[CALL_TRANSCRIPTS].distinct("call_session_id", query):
            get_checkpointer().delete_thread(call_id)
        for name in COLLECTIONS:
            mongo[name].delete_many(query)
    close_workflow()

    logger.info("seed_finished", visits_on=day.isoformat(), records_added=result.added)
    if result.out_of_date:
        logger.warning(
            "demo_visits_are_in_the_past",
            fix="run again with --reset to move the 10 demo visits to tomorrow",
        )


if __name__ == "__main__":
    main()
