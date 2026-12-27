"""The language model, if one is configured, and structured answers from it."""

import os
from functools import lru_cache
from typing import TypeVar

import structlog
from langchain.chat_models import init_chat_model
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import BaseMessage, HumanMessage
from pydantic import BaseModel

from app.core.config import Settings, get_settings

logger = structlog.get_logger(__name__)

MAX_ATTEMPTS = 2

Answer = TypeVar("Answer", bound=BaseModel)


class ModelError(Exception):
    """The model gave no usable answer. Callers continue with their deterministic fallback."""


@lru_cache
def get_chat_model() -> BaseChatModel | None:
    """Return the configured model, or None when the fallback must be used.

    A wrong provider name or a missing provider package is logged and does not stop calls.
    """
    settings = get_settings()
    if not settings.llm_configured:
        return None
    try:
        model = init_chat_model(
            settings.llm_model,
            model_provider=settings.llm_provider,
            api_key=settings.llm_api_key.get_secret_value(),
            timeout=15,
            max_retries=0,
        )
    except Exception as exc:
        # Each provider package raises its own errors for bad settings.
        logger.error("language_model_unavailable", provider=settings.llm_provider, error=str(exc))
        return None
    assert isinstance(model, BaseChatModel)
    return model


def ask_model(
    model: BaseChatModel, messages: list[BaseMessage], answer_type: type[Answer]
) -> Answer:
    """Get a validated answer. After a failure, ask once more and say what was wrong."""
    structured = model.with_structured_output(answer_type)
    problem = ""
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            answer = structured.invoke(messages)
            if isinstance(answer, answer_type):
                return answer
            problem = "the answer did not use the required form"
        except Exception as exc:
            # Network, quota and validation errors differ by provider, and none may end a call.
            problem = f"{type(exc).__name__}: {exc}"[:300]
        logger.warning("model_attempt_failed", attempt=attempt, error=problem)
        messages = [*messages, HumanMessage(f"That failed ({problem}). Fill in the form again.")]
    raise ModelError(problem)


def configure_tracing(settings: Settings) -> None:
    """LangSmith reads environment variables, and values in .env do not get there by themselves."""
    os.environ["LANGSMITH_TRACING"] = "true" if settings.langsmith_configured else "false"
    if settings.langsmith_configured:
        os.environ["LANGSMITH_API_KEY"] = settings.langsmith_api_key.get_secret_value()
        os.environ["LANGSMITH_PROJECT"] = settings.langsmith_project
