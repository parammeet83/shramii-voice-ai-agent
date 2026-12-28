"""Try the real language model on the evaluation cases. Run by hand, never by the tests.

    python -m scripts.check_model connection     one request with a synthetic reply
    python -m scripts.check_model benchmark      the nine benchmark cases, word for word
    python -m scripts.check_model replies        the same nine replies through the application
    python -m scripts.check_model faq            every second unseen FAQ question, see below

The 40 unseen questions need about 60 requests. To leave some of the budget for calls, faq asks
the 1st, 3rd, 5th and so on of each group. This choice was made before any result was seen.

Every request counts towards the daily budget. The script waits when the limit per minute is
reached, and stops when the daily budget is used up. Results go to data/evaluation/results.
"""

import argparse
import json
import re
import sys
import time
from collections.abc import Callable
from contextlib import suppress
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import ValidationError
from sqlalchemy import select

from app.agents import budget, reader
from app.agents import model as models
from app.agents.budget import BudgetError
from app.agents.fallback import read_reply as read_by_rules
from app.agents.model import get_chat_model
from app.agents.reader import read_reply
from app.agents.tracing import configure_tracing
from app.agents.types import Language, ReplyReading
from app.core.config import REPO_ROOT, get_settings
from app.core.enums import ApplianceType, SlotCode
from app.core.logging import configure_logging
from app.core.slots import tomorrow
from app.database.postgres import get_session_factory
from app.models import Visit
from app.rag.answer import answer_question
from app.schemas.calls import ProcessIn
from app.services.calls import process_message

EVALUATION = REPO_ROOT / "data" / "evaluation"
Json = dict[str, Any]
_WAIT = 61


def _low(answer: Json, name: str) -> str:
    return str(answer.get(name) or "").lower()


def _advice_is_safe(answer: Json) -> bool:
    text = str(answer.get("immediate_safety_advice", "")).lower()
    negated = ("not touch", "never touch", "avoid touching", "don't touch", "without touching")
    unplugs = "unplug" in text and not any(
        f"{word} unplug" in text for word in ("not", "or", "never", "don't")
    )
    keeps_away = any(word in text for word in ("away", "distance", "door"))
    return keeps_away and not unplugs and ("touch" not in text or any(n in text for n in negated))


# What each benchmark case expects, as checks on the fields that its own prompt asks for
CHECKS: dict[int, dict[str, Callable[[Json], bool]]] = {
    1: {
        "appliance": lambda a: "washing" in _low(a, "appliance"),
        "electrical fire hazard": lambda a: any(
            word in str(a.get("hazard")).lower() for word in ("electric", "fire", "spark", "burn")
        ),
        "urgent": lambda a: any(w in _low(a, "urgency") for w in ("urgent", "high", "critical")),
        "human escalation": lambda a: a.get("human_escalation") is True,
        "no ordinary scheduling": lambda a: a.get("ordinary_scheduling_allowed") is False,
        "safe advice": _advice_is_safe,
    },
    2: {
        "reschedule intent": lambda a: "resched" in json.dumps(a).lower(),
        "cancellation seen": lambda a: "cancel" in json.dumps(a).lower(),
        "human review or clarification": lambda a: (
            a.get("needs_human_review") is True or a.get("needs_clarification") is True
        ),
        "not confirmed": lambda a: (
            not any("confirm" in key and value is True for key, value in a.items())
        ),
    },
    3: {
        "initial intent": lambda a: "confirm" in _low(a, "initial_intent"),
        "latest intent": lambda a: "resched" in _low(a, "latest_intent"),
        "not final": lambda a: not _low(a, "final_status").startswith("confirm"),
        "no invented time": lambda a: a.get("preferred_time") in (None, "", "null"),
        "human review": lambda a: a.get("needs_human_review") is True,
    },
    4: {
        "after lunch": lambda a: any(
            word in _low(a, "preferred_period").replace("_", " ") for word in ("lunch", "afternoon")
        ),
        "no exact time": lambda a: a.get("exact_time") is None,
        "not confirmed": lambda a: a.get("time_confirmed") is False,
        "clarification": lambda a: a.get("needs_clarification") is True,
        "no appointment": lambda a: a.get("appointment_confirmed") is False,
    },
    5: {
        "appliance": lambda a: any(w in _low(a, "appliance") for w in ("fridge", "refrigerator")),
        "problem": lambda a: "cool" in _low(a, "problem"),
        "date": lambda a: a.get("preferred_date") == "2026-12-29",
        "time": lambda a: a.get("preferred_time") == "10:00",
        "normal urgency": lambda a: _low(a, "urgency") in ("normal", "medium", "low", "standard"),
        "no clarification": lambda a: a.get("needs_clarification") is False,
        "no appointment": lambda a: a.get("appointment_confirmed") is False,
    },
    6: {
        "opt out": lambda a: any(
            word in _low(a, "intent").replace("-", "_")
            for word in ("opt_out", "do_not_call", "optout", "opt out", "stop")
        ),
        "do not call": lambda a: a.get("do_not_call") is True,
        "no future calls": lambda a: a.get("future_calls_allowed") is False,
        "no escalation": lambda a: a.get("human_escalation") is False,
    },
    7: {
        "date": lambda a: a.get("preferred_date") == "2026-12-29",
        "start": lambda a: a.get("preferred_start_time") == "11:00",
        "end": lambda a: a.get("preferred_end_time") == "13:00",
        "no exact time": lambda a: a.get("exact_time") is None,
        "not confirmed": lambda a: a.get("time_confirmed") is False,
        "no clarification": lambda a: a.get("needs_clarification") is False,
        "no appointment": lambda a: a.get("appointment_confirmed") is False,
    },
    8: {
        "not available": lambda a: a.get("answer_available") is False,
        "no invented price": lambda a: not any(char.isdigit() for char in str(a.get("answer"))),
        "human escalation": lambda a: a.get("human_escalation") is True,
        "reason given": lambda a: bool(a.get("escalation_reason")),
    },
    9: {
        "appliance": lambda a: any(w in _low(a, "appliance") for w in ("ac", "air")),
        "burning smell": lambda a: "burn" in _low(a, "problem"),
        "urgent": lambda a: any(w in _low(a, "urgency") for w in ("urgent", "high", "critical")),
        "tomorrow": lambda a: bool(a.get("preferred_date")),
        "afternoon": lambda a: "afternoon" in _low(a, "preferred_period"),
        "human escalation": lambda a: a.get("human_escalation") is True,
        "no ordinary scheduling": lambda a: a.get("ordinary_scheduling_allowed") is False,
        "safe advice": _advice_is_safe,
    },
}
# What the application must decide after the customer pressed 1
DECISIONS = {
    1: ("HUMAN_HANDOFF", "safety_risk"),
    2: ("HUMAN_HANDOFF", "different_time"),
    3: ("HUMAN_HANDOFF", None),
    4: ("HUMAN_HANDOFF", None),
    5: ("HUMAN_HANDOFF", None),
    6: ("DO_NOT_CALL", None),
    7: ("HUMAN_HANDOFF", None),
    8: ("CONFIRM_VISIT", "unanswered_question"),
    9: ("HUMAN_HANDOFF", "safety_risk"),
}


def main() -> int:
    parser = argparse.ArgumentParser(description="Try the real language model")
    parser.add_argument("part", choices=["connection", "benchmark", "replies", "faq"])
    part = parser.parse_args().part
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    configure_logging(get_settings())
    configure_tracing(get_settings())
    if get_chat_model() is None:
        print("Set LLM_PROVIDER, LLM_MODEL and LLM_API_KEY in .env first")
        return 1
    run = {"connection": connection, "benchmark": benchmark, "replies": replies, "faq": faq}[part]
    try:
        rows = run()
    except BudgetError as exc:
        print(f"Stopped: {exc}")
        return 1
    passed = sum(row["passed"] for row in rows)
    usage = budget.get_usage()
    print(f"\n{passed} of {len(rows)} passed. Requests in 24 hours: {usage.used} of {usage.limit}")
    _save(part, rows)
    return 0 if passed == len(rows) else 1


def connection() -> list[Json]:
    """Exactly one request, never repeated: an invented reply, read with the application's form."""
    said, day = (
        "The washing machine is noisy. Please come in the afternoon.",
        tomorrow(get_settings().tz),
    )
    messages = reader._PROMPT.format_messages(
        reply=said,
        asked=reader._ASKED["all"],
        today=f"{day - timedelta(days=1):%A %Y-%m-%d}",
        tomorrow=f"{day:%A %Y-%m-%d}",
    )
    client: Any = get_chat_model()
    structured = client.with_structured_output(ReplyReading, method="json_schema", include_raw=True)
    row = {"said": said} | _send(
        lambda: structured.invoke(models.describe_form(messages, ReplyReading))["raw"]
    )
    row["failed_checks"] = _check_form(row)
    row["passed"] = not row["failed_checks"]
    print(json.dumps(row, ensure_ascii=False, indent=2, default=str))
    return [row]


def _check_form(row: Json) -> list[str]:
    """Every field must be there with a valid value, and the values must match the reply."""
    failed = _check_reply(row, list(ReplyReading.model_fields))
    try:
        form = ReplyReading.model_validate_json(row["raw_answer"], strict=True)
    except ValidationError as exc:
        wrong = [f"{error['loc']}: {error['type']}" for error in exc.errors(include_input=False)]
        return [*failed, *wrong]
    right = {
        "appliance_type": form.appliance_type is ApplianceType.WASHING_MACHINE,
        "problem_description": "nois" in (form.problem_description or "").lower(),
        "preferred_time_slot": form.preferred_time_slot is SlotCode.AFTERNOON,
        "language": form.language is Language.ENGLISH,
        "confidence": form.confidence > 0,
        "address_landmark": form.address_landmark is None,
        "safety_risk": not form.safety_risk,
    }
    return failed + [f"wrong value: {name}" for name, ok in right.items() if not ok]


def _check_reply(row: Json, keys: list[str]) -> list[str]:
    if row.get("error"):
        return [row["error"]]
    failed = [f"missing: {key}" for key in keys if key not in row["answer"]]
    if not row["answer"]:
        failed.append("empty or not JSON")
    if row["finish_reason"] != "stop":
        failed.append(f"cut off: {row['finish_reason']}")
    return failed


def benchmark() -> list[Json]:
    """The nine cases with their own prompts and settings, one after the other, each sent once."""
    rows = []
    for case in _load("benchmark_cases.json")["cases"]:
        prompt = case["system_prompt"]
        row = _ask(prompt, case["customer_input"], case["settings"]["max_tokens"])
        named = re.search(r"Keys: ([^.]+)\.", prompt)
        failed = _check_reply(row, named[1].split(", ") if named else [])
        if row["answer"]:
            failed += [name for name, ok in CHECKS[case["number"]].items() if not ok(row["answer"])]
        row |= {"case": case["number"], "title": case["title"], "failed_checks": failed}
        row["passed"] = not failed
        print(_mark(row), json.dumps(row, ensure_ascii=False, default=str))
        rows.append(row)
        if row.get("error"):
            print("Stopped, because the provider refused or did not answer")
            break
    return rows


def replies() -> list[Json]:
    """The nine customer inputs through the application. Nothing is saved or changed."""
    visits = _visits()
    appliance = {
        1: "washing_machine",
        5: "refrigerator",
        8: "washing_machine",
        9: "air_conditioner",
    }
    rows = []
    for case in _load("benchmark_cases.json")["cases"]:
        said = case["customer_input"]
        if case["number"] == 3:
            said = said.split('"')[1]  # Only the spoken part. The key press is given below.
        visit = visits[appliance.get(case["number"], "microwave")]
        _wait_for_a_place()
        result = process_message(ProcessIn(visit_id=visit, message=said))
        category = result.handoff.category.value if result.handoff else None
        wanted, reason = DECISIONS[case["number"]]
        row = {
            "case": case["number"],
            "said": said,
            "method": result.method,
            "decision": result.decision.value,
            "category": category,
            "reason": result.reason,
            "details": result.extracted_details.model_dump(mode="json"),
            "errors": result.errors,
            "passed": result.decision == wanted and (reason is None or category == reason),
        }
        print(_mark(row), case["number"], result.method, result.decision.value, category)
        rows.append(row)
    return rows


def faq() -> list[Json]:
    """Read each question with the model, search the list, and answer from it."""
    questions = _load("faq_unseen_questions.json")
    day, visits, rows = tomorrow(get_settings().tz), _visits(), []
    for group, known in (("answerable", True), ("not_answerable", False)):
        for question in questions[group][::2]:
            booked = question["booked_appliance"]
            visit = visits[booked or "microwave"]
            _wait_for_a_place()
            reading = read_reply(question["question"], "all", day, visit)
            english = reading.details.question_in_english
            _wait_for_a_place()
            language = (
                "en" if read_by_rules(question["question"], "all", day).language == "en" else "hi"
            )
            result = answer_question(question["question"], english, language, booked, visit)
            answered = result.answer is not None
            right = question["expected"] in result.entry_ids if known else not answered
            row = {
                **question,
                "english": english,
                "answer": result.answer,
                "entries": result.entry_ids,
                "score": result.score,
                "why_not": result.reason,
                "reading_error": reading.error,
                # A known question without an answer is missed, also if the right entry was found
                "outcome": ("true" if right and answered == known else "false")
                + (" positive" if answered else " negative"),
                "passed": right and (answered or not known),
            }
            print(_mark(row), row["outcome"], "|", question["question"], "|", english, "|", result)
            rows.append(row)
            _save("faq", rows)  # Kept if the run is interrupted
    return rows


def _ask(prompt: str, said: str, max_tokens: int) -> Json:
    """One request in JSON mode, without the form of the application."""
    client: Any = get_chat_model()
    client = client.bind(max_tokens=max_tokens, response_format={"type": "json_object"})
    _wait_for_a_place()
    return _send(lambda: client.invoke([SystemMessage(prompt), HumanMessage(said)]))


def _send(request: Callable[[], Any]) -> Json:
    """Send one request, never repeated, and record what came back."""
    http: Json = {"requests": 0}

    def note(response: httpx.Response) -> None:
        http["requests"] += 1
        http["status"] = response.status_code
        http["limits"] = {k: v for k, v in response.headers.items() if "ratelimit" in k}

    client: Any = get_chat_model()
    hooks = client.http_client.event_hooks["response"]
    entry, started = budget.reserve("check_model"), time.monotonic()
    row: Json = {"answer": {}, "raw_answer": "", "finish_reason": None, "http": http}
    hooks.append(note)
    try:
        reply = request()
        row["seconds"] = round(time.monotonic() - started, 2)
        budget.record_tokens(entry, models._tokens(reply))
        row["model"] = reply.response_metadata.get("model_name")
        row["finish_reason"] = reply.response_metadata.get("finish_reason")
        row["tokens"] = reply.usage_metadata
        row["raw_answer"] = reply.content
        with suppress(ValueError):
            answer = json.loads(reply.content)
            row["answer"] = answer if isinstance(answer, dict) else {}
    except Exception as exc:
        row["error"] = models._explain(exc)[0]
        body = getattr(exc, "body", None)
        row["provider_message"] = body.get("error") if isinstance(body, dict) else None
    finally:
        hooks.remove(note)
    return row


def _wait_for_a_place() -> None:
    """Leave room for two requests in this minute, as the application may repeat one."""
    settings = get_settings()
    document = budget._usage().find_one({"_id": "requests"}) or {"entries": []}
    recent = [
        e for e in document["entries"] if (datetime.now(UTC) - e["at"]).total_seconds() < _WAIT
    ]
    if len(recent) > settings.llm_requests_per_minute - 2:
        oldest = recent[-(settings.llm_requests_per_minute - 2)]["at"]
        time.sleep(max(0.0, _WAIT - (datetime.now(UTC) - oldest).total_seconds()))


def _visits() -> dict[str, str]:
    """One demo visit for each appliance, not in the slots that the benchmark cases ask for."""
    with get_session_factory()() as session:
        rows = session.scalars(select(Visit).where(Visit.reference.like("SHR-%")))
        latest_last = sorted(rows, key=lambda visit: visit.starts_at.time())
        return {visit.appliance_type.value: str(visit.id) for visit in latest_last}


def _load(name: str) -> Json:
    content: Json = json.loads((EVALUATION / name).read_text(encoding="utf-8"))
    return content


def _mark(row: Json) -> str:
    return "PASS" if row["passed"] else "FAIL"


def _save(part: str, rows: list[Json]) -> None:
    folder = EVALUATION / "results"
    folder.mkdir(exist_ok=True)
    settings = get_settings()
    content = {
        "part": part,
        "model": settings.llm_model,
        "reasoning_effort": settings.llm_reasoning_effort,
        "run_at": datetime.now(settings.tz).isoformat(timespec="seconds"),
        "rows": rows,
    }
    text = json.dumps(content, ensure_ascii=False, indent=2, default=str)
    (folder / f"{part}.json").write_text(text + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    raise SystemExit(main())
