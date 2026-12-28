"""LangSmith tracing, without personal data.

A trace holds the whole state of a call, with the name, phone number and conversation. Only values
that are known to be harmless are sent: numbers, yes or no, and fixed words such as "confirm".
Everything else becomes "[hidden]" on this computer, before LangSmith's client sends it.
"""

import os
import re
from typing import Any

import langsmith

from app.agents.types import ReplyReading
from app.core.config import Settings

HIDDEN = "[hidden]"

# Fields whose value is one of our own fixed words, a slot, a date or a number, or a list of those
_SAFE_FIELDS = frozenset(
    """
    agent appliance_type asking booking_changed call_status callback_attempts callback_result
    callbacks cancels_and_rearranges category confidence conversation_language customer_choice day
    decision expects human_handoff_required intent invalid_attempts keeps_booked_time langgraph_node
    langgraph_step language ls_integration method offered_slots possible_slots preferred_date
    preferred_time_slot priority refuses_service requested_day requires_human
    responses result safety_risk service_day slot speaker time_is_vague type urgency_level
    """.split()  # noqa: SIM905
)
# Fields whose content is looked at one by one. Any other field with content is hidden as a whole.
_CONTAINERS = frozenset(
    """
    assigned_slot conversation_history decisions errors extracted_details handoff inputs last_input
    outputs scheduled_slot times_asked
    """.split()  # noqa: SIM905
)
_FIXED_WORD = re.compile(r"[A-Za-z_]{1,40}|\d{4}-\d{2}-\d{2}")
_KEY_PRESS = re.compile(r"[0-9*#]")
_ERROR_TYPE = re.compile(r"[A-Za-z_]+")


def mask(data: dict[str, Any]) -> dict[str, Any]:
    """Keep the safe values of the inputs, outputs, metadata or error of one step."""
    return {str(name): _mask(str(name), value, data) for name, value in data.items()}


def _mask(name: str, value: Any, parent: dict[str, Any]) -> Any:
    if value is None or isinstance(value, bool):
        return value
    if name == "error":
        # The type says enough. The text could repeat what the customer said.
        found = _ERROR_TYPE.match(str(value))
        return found[0] if found else HIDDEN
    if name == "value" and parent.get("type") == "key" and _KEY_PRESS.fullmatch(str(value)):
        return value
    if name == "missing_fields" and isinstance(value, list):
        # Written by the language model, so only the names of our own fields are kept.
        return [item if item in ReplyReading.model_fields else HIDDEN for item in value]
    if name in _SAFE_FIELDS:
        if isinstance(value, list):
            return [item if _is_safe(item) else HIDDEN for item in value]
        return value if _is_safe(value) else HIDDEN
    if name in _CONTAINERS and isinstance(value, dict):
        # The questions asked so far are counted by name, such as {"landmark": 1}.
        return value if name == "times_asked" and _is_count(value) else mask(value)
    if name in _CONTAINERS and isinstance(value, list):
        return [mask(item) if isinstance(item, dict) else HIDDEN for item in value]
    return HIDDEN


def _is_safe(value: Any) -> bool:
    if isinstance(value, str):
        return bool(_FIXED_WORD.fullmatch(value))
    return value is None or isinstance(value, (bool, int, float))


def _is_count(value: dict[str, Any]) -> bool:
    return value.keys() <= {"all", "problem", "landmark", "time"} and all(
        isinstance(number, int) for number in value.values()
    )


def masked_client(**settings: Any) -> langsmith.Client:
    """The only client this application may use. The anonymizer covers inputs, outputs, metadata
    and errors."""
    return langsmith.Client(anonymizer=mask, omit_traced_runtime_info=True, **settings)


def configure_tracing(settings: Settings) -> None:
    """Switch tracing on, with the masked client, or off. Other settings on the computer that
    could switch it on are overruled."""
    os.environ["LANGSMITH_TRACING"] = "true" if settings.langsmith_configured else "false"
    if settings.langsmith_configured:
        client = masked_client(
            api_url=settings.langsmith_endpoint,
            api_key=settings.langsmith_api_key.get_secret_value(),
        )
        langsmith.configure(client=client, enabled=True, project_name=settings.langsmith_project)
    else:
        langsmith.configure(enabled=False)
