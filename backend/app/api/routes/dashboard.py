"""Read-only endpoints behind the dashboard. Every value comes from a database query."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import SessionDep, SettingsDep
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
    return CustomerPage(total=total, items=[CustomerOut.model_validate(row) for row in rows])


@router.get("/schedule")
def schedule(session: SessionDep, settings: SettingsDep, day: DayQuery = None) -> ScheduleOut:
    selected = day or tomorrow(settings.tz)
    return ScheduleOut(
        date=selected,
        slots=queries.get_slot_loads(session, selected, settings.tz),
        technicians=[
            TechnicianOut.model_validate(row) for row in queries.list_technicians(session)
        ],
        allocations=[
            AllocationOut.model_validate(row)
            for row in queries.list_allocations(session, selected, settings.tz)
        ],
    )


@router.get("/visits")
def visits(session: SessionDep, settings: SettingsDep, day: DayQuery = None) -> list[VisitOut]:
    """Every visit on a day, including cancelled ones that have no technician."""
    rows = queries.list_visits(session, day or tomorrow(settings.tz), settings.tz)
    return [VisitOut.model_validate(row) for row in rows]


@router.get("/waiting-list")
def waiting_list(session: SessionDep) -> list[WaitingListOut]:
    return [WaitingListOut.model_validate(row) for row in queries.list_waiting(session)]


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
        if transcript := transcripts.get(str(case.call_session_id)):
            case.conversation_history = [TurnOut(**turn) for turn in transcript["turns"]]
            case.calling_back = transcript["status"] == "calling_back"
    return cases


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
