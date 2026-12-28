"""Uploading and reading back are separate results. LangSmith is a stand-in on this computer."""

import importlib
import json
import logging
import os
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import ModuleType, SimpleNamespace
from typing import Any
from uuid import UUID, uuid4

import langsmith
import pytest
from pydantic import SecretStr

from app.core.config import get_settings

KEY = "lsv2_tr_0123456789abcdef_01234"


class StandIn(ThreadingHTTPServer):
    """Answers uploads and reads with the given status."""

    def __init__(self) -> None:
        super().__init__(("127.0.0.1", 0), _Handler)
        self.upload_status = 202
        self.read_status = 403
        self.reason = "Forbidden"
        self.may_answer = threading.Event()
        self.may_answer.set()
        self.seen: list[tuple[str, str]] = []

    @property
    def address(self) -> str:
        return f"http://127.0.0.1:{self.server_address[1]}"

    def count(self, method: str, path: str) -> int:
        return sum(m == method and p.startswith(path) for m, p in self.seen)


class _Handler(BaseHTTPRequestHandler):
    server: StandIn

    def log_message(self, *args: Any) -> None:
        pass

    def _reply(self, status: int, body: dict[str, Any]) -> None:
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:
        if self.path == "/info":
            limits = {
                "use_multipart_endpoint": True,
                "size_limit": 100,
                "size_limit_bytes": 20_000_000,
                "scale_up_nthreads_limit": 1,
                "scale_up_qsize_trigger": 100,
                "scale_down_nempty_trigger": 4,
            }
            return self._reply(200, {"version": "0", "batch_ingest_config": limits})
        self.server.seen.append(("GET", self.path))
        self._reply(self.server.read_status, {"error": self.server.reason})

    def do_POST(self) -> None:
        self.server.seen.append(("POST", self.path))
        if self.headers.get("Transfer-Encoding", "").lower() == "chunked":
            while size := int(self.rfile.readline(), 16):
                self.rfile.read(size)
                self.rfile.readline()
            self.rfile.readline()
        else:
            self.rfile.read(int(self.headers.get("Content-Length", 0)))
        self.server.may_answer.wait(20)
        status = self.server.upload_status
        self._reply(status, {} if status < 300 else {"error": self.server.reason})


@pytest.fixture
def stand_in() -> Iterator[StandIn]:
    server = StandIn()
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server
    server.shutdown()
    server.server_close()


@pytest.fixture
def make_traces(stand_in: StandIn, monkeypatch: pytest.MonkeyPatch) -> Iterator[ModuleType]:
    """The script, pointed at the stand-in. Importing it changes the environment, so that is
    put back at once."""
    environment = dict(os.environ)
    try:
        script = importlib.import_module("scripts.make_traces")
    finally:
        os.environ.clear()
        os.environ.update(environment)
        get_settings.cache_clear()
    settings = SimpleNamespace(
        langsmith_endpoint=stand_in.address,
        langsmith_api_key=SecretStr(KEY),
        langsmith_project="test",
    )

    def play(client: langsmith.Client, project: str) -> dict[str, UUID]:
        ids = {"First call": uuid4(), "Second call": uuid4()}
        with langsmith.tracing_context(enabled=True, project_name=project, client=client):
            for name, run_id in ids.items():
                with langsmith.trace(name, run_id=run_id, client=client):
                    pass
        client.flush(timeout=3)
        return ids

    monkeypatch.setenv("LANGSMITH_DISABLE_RUN_COMPRESSION", "true")
    monkeypatch.setattr(script, "_real", settings)
    monkeypatch.setattr(script, "play", play)
    monkeypatch.setattr(script, "READ_ATTEMPTS", 2)
    monkeypatch.setattr(script, "READ_WAIT_SECONDS", 0.01)
    level = logging.getLogger("langsmith").level
    yield script
    logging.getLogger("langsmith").setLevel(level)


def _printed(capfd: pytest.CaptureFixture[str]) -> str:
    out, err = capfd.readouterr()
    for part in (KEY, KEY[:5], KEY[8:20]):
        assert part not in out + err
    return out


def test_a_key_that_may_only_upload_is_no_failure(
    make_traces: ModuleType, stand_in: StandIn, capfd: pytest.CaptureFixture[str]
) -> None:
    assert make_traces.send() is True
    text = _printed(capfd)
    assert "PASS  LangSmith accepted both traces" in text
    assert text.count("uploaded, but this key may not read it (HTTP 403, Forbidden)") == 2
    assert stand_in.count("POST", "/runs/multipart") >= 1
    # A refusal is final, so each trace is asked for once.
    assert stand_in.count("GET", "/runs/") == 2


def test_a_refused_upload_is_a_failure_and_nothing_is_read(
    make_traces: ModuleType, stand_in: StandIn, capfd: pytest.CaptureFixture[str]
) -> None:
    stand_in.upload_status = 403
    assert make_traces.send() is False
    text = _printed(capfd)
    assert "FAIL  Not uploaded: HTTP 403, Forbidden" in text
    assert "accepted" not in text
    assert stand_in.count("GET", "/runs/") == 0


def test_a_trace_that_cannot_be_found_is_a_failure(
    make_traces: ModuleType, stand_in: StandIn, capfd: pytest.CaptureFixture[str]
) -> None:
    stand_in.read_status = 404
    assert make_traces.send() is False
    text = _printed(capfd)
    assert "PASS  LangSmith accepted both traces" in text
    assert text.count("uploaded, but not found afterwards (HTTP 404") == 2
    assert stand_in.count("GET", "/runs/") == 4


def test_a_key_repeated_by_the_server_is_not_printed(
    make_traces: ModuleType, stand_in: StandIn, capfd: pytest.CaptureFixture[str]
) -> None:
    stand_in.upload_status, stand_in.reason = 403, f"Unknown key {KEY}"
    assert make_traces.send() is False
    assert "FAIL  Not uploaded: HTTP 403\n" in _printed(capfd)


def test_an_upload_without_an_answer_is_a_failure(
    make_traces: ModuleType, stand_in: StandIn, capfd: pytest.CaptureFixture[str]
) -> None:
    stand_in.may_answer.clear()
    assert make_traces.send() is False
    stand_in.may_answer.set()
    assert "FAIL  Not uploaded: no answer in time" in _printed(capfd)


def test_a_connection_error_is_reduced_to_its_type(make_traces: ModuleType) -> None:
    """The library writes a part of the key into this error."""
    error = langsmith.utils.LangSmithConnectionError(f"No connection. API Key: {KEY[:5]}***34")
    assert make_traces._explain(error) == "LangSmithConnectionError"
