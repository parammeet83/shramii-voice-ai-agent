"""The LangGraph workflow that connects the three agents.

LangGraph saves the state in PostgreSQL after each step. The graph pauses at the wait_ steps and at
executive_review, and continues from there when an answer arrives, even after a restart.
"""

from functools import lru_cache
from typing import Any

from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import RetryPolicy
from psycopg import Connection, sql
from psycopg.rows import DictRow, dict_row
from psycopg_pool import ConnectionPool
from pymongo.errors import ConnectionFailure
from sqlalchemy.exc import OperationalError

from app.agents import calling, decision, detail, handoff
from app.core.config import get_settings
from app.graph.state import CallState

# LangGraph manages its own tables. A separate schema keeps them away from ours and Alembic's.
CHECKPOINT_SCHEMA = "langgraph"

_RETRY = RetryPolicy(
    max_attempts=3, initial_interval=0.3, retry_on=(OperationalError, ConnectionFailure)
)

AGENT_OF_STEP = {
    "check_registry": "calling",
    "play_menu": "calling",
    "wait_for_key": "calling",
    "read_key": "calling",
    "ask_details": "detail",
    "wait_for_reply": "detail",
    "read_details": "detail",
    "answer_question": "detail",
    "decide": "decision",
    "repeat_menu": "decision",
    "change_schedule": "decision",
    "suppress_calls": "decision",
    "fill_freed_slot": "decision",
    "record_decision": "decision",
    "create_handoff": "decision",
    "executive_review": "human",
    "start_callback": "calling",
    "pending_customer_acceptance": "calling",
    "read_customer_answer": "calling",
    "apply_final_decision": "decision",
    "finish_call": "decision",
}


def build_graph() -> StateGraph[CallState, None, CallState, CallState]:
    graph = StateGraph(CallState)
    for step in AGENT_OF_STEP:
        module = next(m for m in (calling, detail, decision, handoff) if hasattr(m, step))
        graph.add_node(step, getattr(module, step), retry_policy=_RETRY)

    graph.add_edge(START, "check_registry")
    graph.add_conditional_edges(
        "check_registry", calling.after_registry, {"play_menu": "play_menu", "end": END}
    )
    graph.add_edge("play_menu", "wait_for_key")
    graph.add_edge("wait_for_key", "read_key")
    graph.add_conditional_edges(
        "read_key", calling.after_key, ["ask_details", "answer_question", "decide"]
    )

    graph.add_edge("ask_details", "wait_for_reply")
    graph.add_edge("wait_for_reply", "read_details")
    graph.add_conditional_edges(
        "read_details", detail.after_reply, ["ask_details", "answer_question", "decide"]
    )
    graph.add_conditional_edges("answer_question", detail.after_question, ["ask_details", "decide"])

    graph.add_conditional_edges(
        "decide",
        decision.after_decide,
        [
            "change_schedule",
            "suppress_calls",
            "repeat_menu",
            "record_decision",
        ],
    )
    graph.add_conditional_edges(
        "change_schedule", decision.after_change, ["record_decision", "decide"]
    )
    graph.add_edge("suppress_calls", "record_decision")
    graph.add_edge("repeat_menu", "record_decision")
    graph.add_conditional_edges(
        "record_decision",
        decision.after_record,
        ["wait_for_key", "fill_freed_slot", "create_handoff", "finish_call"],
    )
    graph.add_conditional_edges(
        "fill_freed_slot",
        decision.after_fill,
        ["record_decision", "create_handoff", "finish_call"],
    )

    graph.add_edge("create_handoff", "executive_review")
    graph.add_conditional_edges(
        "executive_review",
        handoff.after_review,
        ["apply_final_decision", "start_callback"],
    )
    graph.add_conditional_edges(
        "start_callback", handoff.after_start, ["executive_review", "pending_customer_acceptance"]
    )
    graph.add_edge("pending_customer_acceptance", "read_customer_answer")
    graph.add_conditional_edges(
        "read_customer_answer",
        handoff.after_answer,
        ["apply_final_decision", "executive_review", "pending_customer_acceptance"],
    )
    graph.add_conditional_edges(
        "apply_final_decision",
        handoff.after_final_decision,
        ["executive_review", "record_decision"],
    )
    graph.add_edge("finish_call", END)
    return graph


@lru_cache
def _get_pool() -> ConnectionPool[Connection[DictRow]]:
    url = get_settings().postgres_url.set(drivername="postgresql")
    return ConnectionPool(
        url.render_as_string(hide_password=False),
        min_size=0,
        max_size=5,
        timeout=5,
        open=True,
        check=ConnectionPool.check_connection,
        kwargs={
            "autocommit": True,
            "prepare_threshold": 0,
            "row_factory": dict_row,
            "connect_timeout": 3,
            "options": f"-c search_path={CHECKPOINT_SCHEMA}",
        },
    )


def get_checkpointer() -> PostgresSaver:
    return PostgresSaver(_get_pool())


@lru_cache
def get_workflow() -> CompiledStateGraph[Any, Any, Any, Any]:
    return build_graph().compile(checkpointer=get_checkpointer(), name="repair_visit_call")


def setup_checkpoints() -> None:
    """Create LangGraph's own tables. Safe to run repeatedly."""
    with _get_pool().connection() as connection:
        schema = sql.Identifier(CHECKPOINT_SCHEMA)
        connection.execute(sql.SQL("CREATE SCHEMA IF NOT EXISTS {}").format(schema))
    get_checkpointer().setup()


def close_workflow() -> None:
    if _get_pool.cache_info().currsize:
        _get_pool().close()
    get_workflow.cache_clear()
    _get_pool.cache_clear()
