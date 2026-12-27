# Executive review workflow

Completion report, 28 December 2026. Every result below comes from a command run on this computer.
No AI provider was chosen or added. Replies are still read by the fixed rules from Phase 2.

## How it works

A customer who wants another time, date or place, asks for an unsupported service, or says
something else the agent does not expect, is not answered by the agent alone. The agent opens a
review case, keeps the booked appointment, and says that it will call back.

```mermaid
stateDiagram-v2
    [*] --> executive_review: unexpected request
    executive_review --> pending_customer_acceptance: decision saved, agent calls back
    executive_review --> completed: customer already agreed with the executive
    pending_customer_acceptance --> completed: customer accepts, availability checked again
    pending_customer_acceptance --> executive_review: rejected, question answered, no answer three times, or slot taken
    pending_customer_acceptance --> executive_will_call: customer knows when the executive will phone
    executive_will_call --> pending_customer_acceptance: new decision
    executive_will_call --> completed: customer already agreed with the executive
    completed --> [*]
```

`backend/app/services/reviews.py` holds this table of allowed moves and refuses any other.

| Executive's choice | What the agent does |
| --- | --- |
| Accept request | Offers what the customer asked for. If the request fits two slots, the executive picks one |
| Reject request | Explains, and proposes keeping the existing appointment |
| Request clarification | Asks the executive's question. The customer answers aloud |
| Propose another time | Offers a time the executive chose |
| Phone them myself | Tells the customer when the executive will phone |
| Cancel the visit | Proposes cancelling |

**The appointment changes only after a yes**: the customer presses 1, says a plain yes, or has
agreed directly with the executive, who then confirms that on the form. At that moment the
availability is checked again, and the change is one database transaction. If it fails, the original
appointment is intact and the case returns to the executive.

### In LangGraph

The workflow already runs in the real LangGraph graph from Phase 2, so these are real steps:

| Step in the graph | Represents |
| --- | --- |
| `executive_review` | Pause for the executive |
| `start_callback` | Saving the decision and proposal, and calling the customer |
| `pending_customer_acceptance` | Pause for the customer |
| `read_customer_answer` | Accepted, rejected, answered or no answer |
| `apply_final_decision` | Final decision and scheduling update, in one transaction |

Both pauses are saved in PostgreSQL and survive a restart.

## Database changes

Migrations `0003` and `0004`. Nothing was removed.

- `human_escalations`: the customer's words, requested day, slots and location, the review stage,
  the time of a personal call, the latest result, and two more reasons.
- `executive_decisions` (new): each decision, the proposed appointment, the call back's status and
  number of attempts, and the customer's answer.
- `escalation_notes` (new): notes by executives.

They are new tables because one case can have several decisions and notes, and each must be kept.

## API changes

| Request | Change |
| --- | --- |
| `GET /api/v1/escalations` | Also returns the request, stage, decisions and notes. `?resolved=true` lists settled cases |
| `POST /api/v1/escalations/{id}/resolve` | New actions `accept`, `reject`, `clarify`, `move`, `human_call` beside `keep` and `cancel` |
| `POST /api/v1/escalations/{id}/notes` | New. Adds a note |
| `POST /api/v1/calls/{id}/respond` | Also takes the customer's answer to a call back |

## Frontend changes

The Human Escalations page shows the customer, existing appointment, requested alternative, the
customer's own words, the reason, category, priority, status, all decisions and notes, and settled
cases. On AI Calling, a customer who is being called back has an **Answer call back** button.

## Tests

| # | Scenario | Result |
| --- | --- | --- |
| 1 | Alternative time request, and another date | Passed |
| 2 | Alternative location request | Passed |
| 3 | Executive approval | Passed |
| 4 | Executive rejection | Passed |
| 5 | Customer accepts | Passed |
| 6 | Customer rejects | Passed |
| 7 | Customer does not answer | Passed |
| 8 | Slot becomes unavailable before acceptance | Passed |
| 9 | Booking unchanged through four decisions in a row | Passed |
| 10 | Two customers accept the last slot at the same moment | One moved, the other kept their appointment |

- All backend tests at that time: 229 passed. See [the audit](PHASE_2_VERIFICATION.md) for the latest. The 38 tests from Phase 1 are unchanged.
- The whole workflow in Chrome, with a simulated microphone: 11 of 11 checks passed.
- All 10 pages at three screen sizes, and all menu links: 32 of 32 passed.

The scenario tests are in `backend/tests/test_executive_review.py`.

## Demonstration

1. Run `.\scripts\start-all.ps1 -ResetDemo` and open <http://localhost:3000/calls> in Chrome.
2. Call **Rohit Sharma** and press **1**. Say "My machine is noisy, near City Mall, change it to 4 to
   6 pm". The agent speaks Hindi to this customer, so set **I speak** to English for this sentence.
3. Open **Human Escalations**. Choose **Accept request**, fill in your name and a reason, and press
   **Save and call the customer**.
4. On **AI Calling**, the appointment is still 9 to 11. Press **Answer call back**.
5. Press **1** to accept, and the visit moves to 4 to 6. Press **2** instead, and it stays at 9 to 11
   and the case returns to the executive.

To see a slot being refused, ask for 11 to 1 as **Nikhil Bhosale** and accept it as the executive.

## Remaining limitations

1. The agent recognises other requests by known words. An unusual request may be taken as a
   description of the problem. A language model would improve this.
2. A customer who presses 3 and picks a time the agent itself offered is moved without a review,
   because that is an expected answer and the customer chose it.
3. "The customer already agreed" relies on the executive's word. It is recorded with their name.
4. Anyone who opens the dashboard can act as an executive, because there is no sign-in. The name is
   typed, not verified.
5. Calls back are simulated and answered in the dashboard. Nothing rings, and a missed call back is
   not repeated by itself.
6. The new address is saved as typed. The city and postal code do not change.
7. A live microphone and spoken Hindi were not part of these tests.
