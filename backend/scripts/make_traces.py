"""Make the two LangSmith traces of the assignment: one successful call and one that fails safely.

    python -m scripts.make_traces           check on this computer what would be sent. Sends nothing
    python -m scripts.make_traces --send    the same check, then send both traces to LangSmith

The calls use fictional customers in a temporary database, and no language model. Nothing is sent if
the check finds a personal detail. --send needs LANGSMITH_TRACING=true and LANGSMITH_API_KEY in
.env. See docs/LANGSMITH_SETUP.md.
"""

import argparse
import json
import os
import re
import sys
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

from app.core.config import REPO_ROOT, Settings, get_settings

# The temporary databases must be chosen before anything else reads the settings.
_real = Settings()
os.environ["POSTGRES_DB"] = f"{_real.postgres_db}_trace"
os.environ["MONGODB_DB"] = f"{_real.mongodb_db}_trace"
os.environ["LOG_LEVEL"] = "WARNING"
os.environ["LLM_PROVIDER"] = os.environ["LLM_API_KEY"] = ""
get_settings.cache_clear()

import langsmith  # noqa: E402
import psycopg  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from psycopg import sql  # noqa: E402
from sqlalchemy import select  # noqa: E402

from app.agents.tracing import masked_client  # noqa: E402
from app.core.logging import configure_logging  # noqa: E402
from app.core.slots import tomorrow  # noqa: E402
from app.database.mongo import (  # noqa: E402
    get_mongo_client,
    get_mongo_database,
    initialise_collections,
)
from app.database.postgres import get_engine, get_session_factory  # noqa: E402
from app.graph.workflow import close_workflow, setup_checkpoints  # noqa: E402
from app.models import HumanEscalation, Visit  # noqa: E402
from app.schemas.calls import SimulateCallIn  # noqa: E402
from app.services.calls import simulate_call  # noqa: E402
from app.services.scheduling import get_booking  # noqa: E402
from app.services.seeding import clear_demo_activity, seed  # noqa: E402

CALLS: dict[str, tuple[str, list[dict[str, str]]]] = {
    "Successful call: visit confirmed": (
        "SHR-1001",
        [
            {"type": "key", "value": "1"},
            {
                "type": "text",
                "value": "The fridge is not cooling. The landmark is City Mall. "
                "The booked time is fine.",
            },
        ],
    ),
    "Failed call: no definite time, handed to a person": (
        "SHR-1009",
        [
            {"type": "key", "value": "3"},
            {"type": "text", "value": "Come sometime after lunch, maybe"},
            {"type": "text", "value": "Not heating"},
            {"type": "text", "value": "near the school"},
        ],
    ),
}


@contextmanager
def temporary_databases() -> Iterator[None]:
    name = get_settings().postgres_db
    assert name.endswith("_trace")
    with psycopg.connect(
        host=_real.postgres_host,
        port=_real.postgres_port,
        user=_real.postgres_user,
        password=_real.postgres_password.get_secret_value(),
        dbname=_real.postgres_db,
        autocommit=True,
        connect_timeout=5,
    ) as connection:
        drop = sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name))
        connection.execute(drop)
        get_mongo_client().drop_database(get_settings().mongodb_db)
        connection.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
        try:
            command.upgrade(Config(REPO_ROOT / "backend" / "alembic.ini"), "head")
            setup_checkpoints()
            initialise_collections(get_mongo_database())
            yield
        finally:
            close_workflow()
            get_engine().dispose()
            connection.execute(drop)
            get_mongo_client().drop_database(get_settings().mongodb_db)


def play(client: langsmith.Client, project: str) -> dict[str, UUID]:
    """Play both calls, each as one trace. Returns the id of each trace."""
    with get_session_factory().begin() as session:
        clear_demo_activity(session)
        seed(session, tomorrow(get_settings().tz), get_settings().tz)
    langsmith.configure(client=client, enabled=True, project_name=project)
    ids = {}
    try:
        for name, (reference, responses) in CALLS.items():
            with get_session_factory()() as session:
                visit = session.scalars(select(Visit).where(Visit.reference == reference)).one()
                before = get_booking(session, visit.id)
            ids[name] = uuid4()
            with langsmith.trace(name, run_id=ids[name], client=client) as run:
                body = SimulateCallIn.model_validate({"visit_id": visit.id, "responses": responses})
                call = simulate_call(body)
                with get_session_factory()() as session:
                    after = get_booking(session, visit.id)
                    case = call.escalation_id and session.get(HumanEscalation, call.escalation_id)
                assert before and after
                moved = (before.technician_id, before.starts_at) != (
                    after.technician_id,
                    after.starts_at,
                )
                decision = call.decisions[-1]
                run.end(
                    outputs={
                        "result": "handed_to_a_person"
                        if call.human_handoff_required
                        else "visit_confirmed",
                        "call_status": call.call_status,
                        "decisions": call.decisions,
                        "handoff": {"category": case.reason.value if case else None},
                        "extracted_details": call.extracted_details.model_dump(mode="json")
                        if call.extracted_details
                        else None,
                        "human_handoff_required": call.human_handoff_required,
                        "booking_changed": moved,
                    }
                )
            print(f"  {name}: {decision['decision']}, booking changed: {moved}")
    finally:
        client.flush(timeout=60)
        langsmith.configure(client=None, enabled=False, project_name=None)
    return ids


def personal_details() -> set[str]:
    """Everything about the fictional people, and everything said in the two calls."""
    found: set[str] = set()
    for file in ("customers", "technicians"):
        path = REPO_ROOT / "data" / "seed" / f"{file}.json"
        for person in json.loads(path.read_text(encoding="utf-8")):
            found |= set(person["full_name"].split()) | {person["phone_number"][1:]}
            found |= {person[k] for k in ("address_line", "landmark", "postal_code") if k in person}
    with get_session_factory()() as session:
        for visit in session.scalars(select(Visit)):
            found |= {str(visit.id), str(visit.customer_id)}
            if visit.issue_description:
                found.add(visit.issue_description)
    said = [r["value"] for _, replies in CALLS.values() for r in replies if r["type"] == "text"]
    found |= {part for text in said for part in re.split(r"[.,] ?", text) if part}
    found |= {"City Mall", "the school", "cooling", "heating", "lunch"}
    # Words of the agent. If one is found, the conversation was sent.
    return found | {"Press 1", "Shramii AI", "appliance problem"}


def leaks(sent: str) -> list[str]:
    return sorted(d for d in personal_details() if d.lower() in sent.lower())


class _Listener(BaseHTTPRequestHandler):
    """Takes the place of LangSmith on this computer and keeps everything it receives."""

    received = bytearray()

    def log_message(self, *args: Any) -> None:
        pass

    def _reply(self, code: int, body: bytes) -> None:
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        batches = {
            "use_multipart_endpoint": True,
            "size_limit": 100,
            "size_limit_bytes": 20_000_000,
            "scale_up_nthreads_limit": 1,
            "scale_up_qsize_trigger": 100,
            "scale_down_nempty_trigger": 4,
        }
        self._reply(200, json.dumps({"version": "0", "batch_ingest_config": batches}).encode())

    def do_POST(self) -> None:
        if self.headers.get("Transfer-Encoding", "").lower() == "chunked":
            while size := int(self.rfile.readline(), 16):
                self.received.extend(self.rfile.read(size))
                self.rfile.readline()
            self.rfile.readline()
        else:
            self.received.extend(self.rfile.read(int(self.headers.get("Content-Length", 0))))
        self._reply(202, b"{}")

    do_PATCH = do_POST


def check_locally(save_to: Path | None) -> bool:
    """Send both traces to this computer only, and search all of it for personal details."""
    os.environ["LANGSMITH_DISABLE_RUN_COMPRESSION"] = "true"
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Listener)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    address = f"http://127.0.0.1:{server.server_address[1]}"
    try:
        play(masked_client(api_url=address, api_key="local-check-only"), "local-check")
    finally:
        server.shutdown()
    sent = _Listener.received.decode("utf-8", errors="replace")
    if save_to:
        save_to.write_text(sent, encoding="utf-8")
    steps = {s for s in ("read_key", "read_details", "decide", "create_handoff") if s in sent}
    if len(steps) < 4:
        print(f"FAIL  The local copy is incomplete: only {sorted(steps)}")
        return False
    if found := leaks(sent):
        print(f"FAIL  Personal details in the traces: {found}")
        return False
    print(f"PASS  {len(sent):,} characters checked. No personal detail and no conversation in them")
    return True


def send() -> bool:
    """Send both traces, read them back from LangSmith, and check them again."""
    client = masked_client(api_key=_real.langsmith_api_key.get_secret_value())
    ids = play(client, _real.langsmith_project)
    good = True
    for name, run_id in ids.items():
        run = _read_back(client, run_id)
        if run is None:
            print(f"FAIL  {name}: LangSmith does not have it")
            good = False
            continue
        steps = list(client.list_runs(project_name=_real.langsmith_project, trace_id=run_id))
        found = leaks(json.dumps([step.model_dump(mode="json") for step in steps], default=str))
        good = good and bool(steps) and not found
        print(
            f"{'FAIL' if found else 'PASS'}  {name}: {len(steps)} steps. Found: {found or 'none'}"
        )
        print(f"      {client.get_run_url(run=run)}")
    return good


def _read_back(client: langsmith.Client, run_id: UUID) -> Any:
    for _ in range(10):
        try:
            return client.read_run(run_id)
        except langsmith.utils.LangSmithError:
            threading.Event().wait(3)  # LangSmith needs a moment to store a trace
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("--send", action="store_true", help="send the traces after the check")
    parser.add_argument("--save", type=Path, help="keep a copy of the local check in this file")
    options = parser.parse_args()
    configure_logging(get_settings())
    if options.send and not _real.langsmith_configured:
        print(
            "Set LANGSMITH_TRACING=true and LANGSMITH_API_KEY in .env. See docs/LANGSMITH_SETUP.md"
        )
        return 1
    with temporary_databases():
        print("Check on this computer:")
        if not check_locally(options.save):
            return 1
        if not options.send:
            print("Nothing was sent to LangSmith.")
            return 0
        os.environ.pop("LANGSMITH_DISABLE_RUN_COMPRESSION", None)
        print("Sending to LangSmith:")
        return 0 if send() else 1


if __name__ == "__main__":
    sys.exit(main())
