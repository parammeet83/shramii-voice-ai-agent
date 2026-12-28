"""Read-only endpoints behind the dashboard. Every value comes from a database query."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy.orm import Session

from app.agents.fallback import mentions_gas
from app.api.deps import SessionDep, SettingsDep
from app.core.enums import EscalationReason
from app.core.slots import tomorrow
from app.database.mongo import COLLECTIONS, get_mongo_database
from app.schemas.calls import TurnOut
from app.schemas.dashboard import (
    AllocationOut,
    CustomerOut,
    CustomerPage,
    EscalationOut,
    OverviewOut,
    ScheduleOut,
    TechnicianOut,
    VisitOut,
    WaitingListOut,
)
from app.schemas.health import SystemStatusOut
from app.services import queries
from app.services.activity import get_transcripts
from app.services.call_records import opted_out_numbers

router = APIRouter(prefix="/api/v1", tags=["dashboard"])

DayQuery = Annotated[
    date | None,
    Query(
        alias="date",
        description="Business day. Defaults to tomorrow.",
        ge=date(2000, 1, 1),
        le=date(2100, 1, 1),
    ),
]


@router.get("/overview")
def overview(session: SessionDep, settings: SettingsDep, day: DayQuery = None) -> OverviewOut:
    return queries.get_overview(session, day or tomorrow(settings.tz), settings.tz)


@router.get("/customers")
def customers(
    session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0, le=1_000_000)] = 0,
) -> CustomerPage:
    total, rows = queries.list_customers(session, limit, offset)
    items = [CustomerOut.model_validate(row) for row in rows]
    _mark_do_not_phone(session, items)
    return CustomerPage(total=total, items=items)


@router.get("/schedule")
def schedule(session: SessionDep, settings: SettingsDep, day: DayQuery = None) -> ScheduleOut:
    selected = day or tomorrow(settings.tz)
    allocations = [
        AllocationOut.model_validate(row)
        for row in queries.list_allocations(session, selected, settings.tz)
    ]
    _mark_do_not_phone(session, [allocation.visit.customer for allocation in allocations])
    return ScheduleOut(
        date=selected,
        slots=queries.get_slot_loads(session, selected, settings.tz),
        technicians=[
            TechnicianOut.model_validate(row) for row in queries.list_technicians(session)
        ],
        allocations=allocations,
    )


@router.get("/visits")
def visits(session: SessionDep, settings: SettingsDep, day: DayQuery = None) -> list[VisitOut]:
    """Every visit on a day, including cancelled ones that have no technician."""
    rows = queries.list_visits(session, day or tomorrow(settings.tz), settings.tz)
    found = [VisitOut.model_validate(row) for row in rows]
    _mark_do_not_phone(session, [visit.customer for visit in found])
    return found


@router.get("/waiting-list")
def waiting_list(session: SessionDep) -> list[WaitingListOut]:
    entries = [WaitingListOut.model_validate(row) for row in queries.list_waiting(session)]
    _mark_do_not_phone(session, [entry.customer for entry in entries])
    return entries


@router.get("/escalations")
def escalations(
    session: SessionDep,
    resolved: Annotated[bool, Query(description="Settled cases instead of open ones")] = False,
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
) -> list[EscalationOut]:
    """Review cases with everything the executive needs to decide."""
    rows = queries.list_escalations(session, resolved=resolved, limit=limit)
    cases = [EscalationOut.model_validate(row) for row in rows]
    calls = [case.call_session_id for case in cases if case.call_session_id]
    transcripts = get_transcripts(calls)
    opted_out = opted_out_numbers(session, {case.customer.phone_number for case in cases})
    for case in cases:
        case.do_not_phone = case.customer.phone_number in opted_out
        if case.reason is EscalationReason.SAFETY_RISK:
            # The same rule that chose the safety message
            gas = mentions_gas(f"{case.customer_request or ''} {case.summary}")
            case.danger = "gas" if gas else "electrical"
        if transcript := transcripts.get(str(case.call_session_id)):
            case.conversation_history = [TurnOut(**turn) for turn in transcript["turns"]]
            case.calling_back = transcript["status"] == "calling_back"
    return cases


def _mark_do_not_phone(session: Session, customers: list[CustomerOut]) -> None:
    opted_out = opted_out_numbers(session, {customer.phone_number for customer in customers})
    for customer in customers:
        customer.do_not_phone = customer.phone_number in opted_out


@router.get("/system/status")
def system_status(settings: SettingsDep) -> SystemStatusOut:
    database = get_mongo_database()
    return SystemStatusOut(
        environment=settings.app_env,
        business_timezone=settings.business_timezone,
        llm_configured=settings.llm_configured,
        langsmith_configured=settings.langsmith_configured,
        mongo_documents={name: database[name].count_documents({}) for name in COLLECTIONS},
    )
