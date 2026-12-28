"""The nine scenarios of docs/DEMO_GUIDE.md, with its exact sentences, in one run after a reset."""

from concurrent.futures import ThreadPoolExecutor
from typing import Any

from app.core.enums import VisitStatus
from tests.helpers import Desk, Json, key, kinds, says


def test_the_demo_guide(desk: Desk) -> None:
    def status(reference: str) -> VisitStatus:
        return desk.visit(reference).status

    def cases(resolved: str = "false") -> dict[str, Any]:
        found = desk.client.get(f"/api/v1/escalations?resolved={resolved}").json()
        return {case["customer"]["full_name"]: case for case in found}

    # 1. Confirmed appointment
    fine = says("The fridge is not cooling. The landmark is City Mall. The booked time is fine.")
    assert "confirm_visit" in str(kinds(desk.call("SHR-1001", key("1"), fine))).lower()
    assert status("SHR-1001") is VisitStatus.CONFIRMED

    # 2. Rescheduling request: a person decides, and the booking stays
    slot = desk.booked_slot("SHR-1008")
    other_time = says("It does not spin. The landmark is the bus depot. Change it to 4 to 6 pm.")
    moved = desk.call("SHR-1008", key("1"), other_time)
    assert cases()["Harpreet Singh"]["requested_slots"] == ["evening"]
    assert desk.booked_slot("SHR-1008") == slot

    # 3. Ambiguous reply
    # The agent does not trust an unclear reply, so it asks for each detail again
    unclear = [
        says("Come sometime after lunch, maybe"),
        says("Not heating"),
        says("near the school"),
    ]
    vague = desk.call("SHR-1009", key("3"), *unclear)
    assert "Nikhil Bhosale" in cases()
    assert status("SHR-1009") is VisitStatus.NEEDS_HUMAN

    # 4. Hindi and Hinglish
    hindi = says("माइक्रोवेव गरम नहीं हो रहा है। सिटी मॉल के पास। समय ठीक है।")
    desk.call("SHR-1005", key("1"), hindi)
    hinglish = says("AC thanda nahi kar raha hai. City Mall ke paas. Time theek hai.")
    desk.call("SHR-1004", key("1"), hinglish)
    assert status("SHR-1005") is VisitStatus.CONFIRMED
    assert status("SHR-1004") is VisitStatus.CONFIRMED

    # 5. Electrical and gas danger
    desk.call("SHR-1002", key("1"), says("There is a burning smell from the machine"))
    desk.call("SHR-1006", key("1"), says("I smell gas near the machine"))
    found = cases()
    assert (found["Rohit Sharma"]["danger"], found["Thomas Mathew"]["danger"]) == (
        "electrical",
        "gas",
    )
    assert found["Rohit Sharma"]["priority"] == found["Thomas Mathew"]["priority"] == "urgent"

    # 6. Do not call
    desk.call("SHR-1003", says("Do not call me again"))
    assert cases()["Meera Iyer"]["do_not_phone"]
    again = desk.client.post(
        "/api/v1/calls/simulate", json={"visit_id": str(desk.visit("SHR-1003").id)}
    )
    assert again.status_code == 409

    # 7. The executive accepts, the customer agrees, and only then the visit moves
    accepted = desk.executive(moved, action="accept", slot="evening")
    assert accepted.status_code == 200, accepted.text
    assert desk.booked_slot("SHR-1008") == slot
    assert desk.respond(moved, key("1")).status_code == 200
    assert desk.booked_slot("SHR-1008") != slot
    assert status("SHR-1008") is VisitStatus.CONFIRMED

    # 8. Two executives settle one case at the same moment
    with ThreadPoolExecutor(2) as pool:
        answers = list(pool.map(lambda _: desk.resolve(vague, action="reject"), range(2)))
    assert sorted(answer.status_code for answer in answers) == [200, 409]
    settled: Json = cases("true")["Nikhil Bhosale"]
    assert len(settled["decisions"]) == 1

    # 9. Everything is read from the databases again
    overview = desk.client.get("/api/v1/overview").json()
    assert (overview["urgent_escalations"], overview["do_not_call"]) == (2, 1)
    assert len(desk.client.get("/api/v1/conversations").json()) == 8
