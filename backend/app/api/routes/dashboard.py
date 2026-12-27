"""Read-only endpoints behind the dashboard. Every value comes from a database query."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import SessionDep, SettingsDep
from app.core.slots import tomorrow
from app.database.mongo import COLLECTIONS, get_mongo_database
from app.schemas.dashboard import (
    AllocationOut,
    CustomerOut,
    CustomerPage,
    EscalationOut,
    OverviewOut,
    ScheduleOut,
    TechnicianOut,
    WaitingListOut,
)
from app.schemas.health import SystemStatusOut
from app.services import queries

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


@router.get("/waiting-list")
def waiting_list(session: SessionDep) -> list[WaitingListOut]:
    return [WaitingListOut.model_validate(row) for row in queries.list_waiting(session)]


@router.get("/escalations")
def escalations(session: SessionDep) -> list[EscalationOut]:
    return [
        EscalationOut.model_validate(row) for row in queries.list_unresolved_escalations(session)
    ]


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
