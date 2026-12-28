"""What the dashboard shows after calls and executive decisions. Every value comes from the API."""

from typing import Any

import pytest

from app.models import Customer, DoNotCallEntry
from tests.helpers import Desk, Json, key, says

OPT_OUT = says("Do not call me again")


def get(desk: Desk, path: str) -> Any:
    response = desk.client.get(f"/api/v1/{path}")
    assert response.status_code == 200, response.text
    return response.json()


def numbers(desk: Desk) -> tuple[Any, ...]:
    """Confirmed, not answered yet, cancelled, need a person, urgent, do not call"""
    body = get(desk, "overview")
    by_status = body["visits_by_status"]
    return (
        *(by_status.get(status, 0) for status in ("confirmed", "scheduled", "cancelled")),
        body["unresolved_escalations"],
        body["urgent_escalations"],
        body["do_not_call"],
    )


def test_the_overview_follows_every_call(desk: Desk) -> None:
    assert numbers(desk) == (0, 10, 0, 0, 0, 0)

    details = says("The fridge is not cooling, near the bus stop, the booked time is fine")
    desk.call("SHR-1001", key("1"), details)
    assert numbers(desk) == (1, 9, 0, 0, 0, 0)

    danger = desk.call("SHR-1002", key("1"), says("There is a burning smell"))
    assert numbers(desk) == (1, 8, 0, 1, 1, 0)

    desk.call("SHR-1003", OPT_OUT)
    assert numbers(desk)[-1] == 1

    before = numbers(desk)
    assert desk.resolve(danger, action="keep").status_code == 200
    after = numbers(desk)
    assert (after[3], after[4]) == (before[3] - 1, before[4] - 1)


@pytest.mark.parametrize(
    ("said", "danger"),
    [
        ("There is a burning smell", "electrical"),
        ("फ्रिज से चिंगारी निकल रही है", "electrical"),
        ("I smell gas near it", "gas"),
        ("घर में गैस लीक हो रही है", "gas"),
    ],
)
def test_a_case_names_the_danger(desk: Desk, said: str, danger: str) -> None:
    """The label matches the safety message that the customer heard."""
    desk.call("SHR-1001", key("1"), says(said))
    case = get(desk, "escalations")[0]
    assert (case["danger"], case["priority"]) == (danger, "urgent")


def test_a_case_without_danger_has_no_danger_label(desk: Desk) -> None:
    desk.call("SHR-1001", key("1"), says("Can you also repair my TV"))
    assert get(desk, "escalations")[0]["danger"] is None


def test_every_page_marks_a_customer_who_opted_out(desk: Desk) -> None:
    entry = get(desk, "waiting-list")[0]
    waiting = desk.session.get_one(Customer, entry["customer"]["id"])
    desk.session.add(DoNotCallEntry(phone_number=waiting.phone_number, customer_id=waiting.id))
    desk.session.commit()
    desk.call("SHR-1001", OPT_OUT)
    booked = desk.visit("SHR-1001").customer.full_name

    def marked(customers: list[Json]) -> set[str]:
        return {customer["full_name"] for customer in customers if customer["do_not_phone"]}

    assert marked(get(desk, "customers?limit=100")["items"]) == {booked, waiting.full_name}
    assert marked([visit["customer"] for visit in get(desk, "visits")]) == {booked}
    assert marked([row["customer"] for row in get(desk, "waiting-list")]) == {waiting.full_name}
    schedule = [row["visit"]["customer"] for row in get(desk, "schedule")["allocations"]]
    assert marked(schedule) <= {booked}


def test_a_case_settled_between_two_reads_is_never_missing(desk: Desk) -> None:
    """The page reads open cases first, then settled ones, and shows a case in both as settled."""
    call = desk.call("SHR-1001", key("1"), says("Can you also repair my TV"))
    opened = get(desk, "escalations")
    assert desk.resolve(call, action="reject").status_code == 200
    settled = get(desk, "escalations?resolved=true")
    assert call["escalation_id"] in {case["id"] for case in opened}
    assert call["escalation_id"] in {case["id"] for case in settled}
