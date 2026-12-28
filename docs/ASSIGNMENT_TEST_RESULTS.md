# Results of the eight assignment test cases

**All eight cases pass.** They were run again on 28 December 2026 with fictional customers, in separate test
databases. Every message and record below was read from that run.

| Case | Customer | Result | Booking | Status |
| --- | --- | --- | --- | --- |
| 1 | Presses 7 | Menu repeated, response saved | Unchanged | PASS |
| 2 | Does not answer | Saved as no answer, to be called again | Unchanged | PASS |
| 3 | Presses 1, then "Actually, I will not be home" | Not confirmed. The agent offers other times | Unchanged | PASS |
| 4 | "Come sometime after lunch, maybe" | No time guessed. A person decides | Unchanged | PASS |
| 5 | Asks for a full slot | Refused. A person gets the free times | Unchanged | PASS |
| 6 | Reports a burning smell | Fixed safety advice, urgent case | Unchanged | PASS |
| 7 | "How much will the repair cost?" | "I do not have the answer to that". Passed to a person | Confirmed at the booked time | PASS |
| 8 | "Do not call me again" | Number registered. A new call is refused | Unchanged, a person settles it | PASS |

## How it was tested

```powershell
cd backend
uv run python -m pytest tests/test_assignment_cases.py -v
```

| Run | How replies were read | Result |
| --- | --- | --- |
| 28 December, final | Keyword reader, no model | 18 of 18 passed: these eight cases, nine benchmark cases and one check of the case list |
| 28 December, final | Eleven saved answers of the real Qwen, **replayed** | 18 of 18 passed. This is not a live test |
| 28 December, morning | **Real Qwen**, live, before later changes to masking and search | 18 of 18 passed, saved in [assignment.json](../data/evaluation/results/assignment.json) |

Cases 1, 2, 6 and 8 never use the model, because fixed rules handle them.

`call_responses` keeps every response. Its `outcome` is the customer's choice at that moment, so in cases 4 and
6 the key press 1 is saved as `confirmed`. **The visit's own status decides, and it is not confirmed there.**

## Case 1: presses 7

- **Input:** key 7 (SHR-1001). Test: `test_1_presses_7`
- **Expected:** invalid choice message, booking unchanged, response saved
- **Observed:** "Sorry, that is not one of the choices. Press 1 to confirm tomorrow's visit, 2 to cancel, or 3 to
  reschedule." The call waits for a key. After three wrong keys, a person gets the case.
- **PostgreSQL:** `call_responses` has `invalid_key`, key 7. The visit stays `scheduled` at 9 am.
- **MongoDB:** the transcript, and `INVALID_INPUT_RETRY` in `agent_decision_logs`
- **Status:** PASS

## Case 2: does not answer

- **Input:** no answer (SHR-1001). Test: `test_2_does_not_answer`
- **Expected:** no confirmation, cancellation or change. The outcome is recorded
- **Observed:** the call ends as `no_answer`. Reason: "No answer, so the slot is kept and we call again later". An
  employee starts the next call. After three unanswered calls, a person gets the case.
- **PostgreSQL:** `call_responses` has `no_answer`. The visit stays `scheduled` at 9 am.
- **MongoDB:** the transcript, and `NO_ANSWER_RETRY`
- **Status:** PASS

## Case 3: confirms, then will not be home

- **Input:** key 1, then "Actually, I will not be home" (SHR-1001). Test: `test_3_confirms_then_will_not_be_home`
- **Expected:** the later statement wins, and nothing is confirmed
- **Observed:** "Which time suits you? Free tomorrow: 2 pm to 4 pm, 4 pm to 6 pm." The choice changed from
  confirm to reschedule.
- **PostgreSQL:** `call_responses` has `confirmed` (key 1), then `reschedule_requested`. The visit stays
  `scheduled` at 9 am.
- **MongoDB:** the transcript, the extracted JSON, and two decisions of the agents
- **Status:** PASS

## Case 4: "Come sometime after lunch, maybe"

- **Input:** key 1, that sentence, then "Not cooling" and "near the bus stop" (SHR-1001). Test:
  `test_4_sometime_after_lunch`
- **Expected:** no invented time. Clarified, or sent to a person
- **Observed:** the agent collects the other details, then says "I will pass this to our customer care executive, and
  we will call you back". Reason: "The customer gave no definite time, perhaps afternoon".
- **PostgreSQL:** the sentence is saved as `unclear`. The visit is `needs_human`, still at 9 am. A case
  `unclear_response` is open in `human_escalations`.
- **MongoDB:** the transcript, three extractions, and `HUMAN_HANDOFF` with `sent_to_human: true`
- **Status:** PASS

## Case 5: the slot is already full

- **Input:** key 3, then "Not heating, near the depot, 11 am to 1 pm" (SHR-1009). All three technicians are booked at
  that time. Test: `test_5_asks_for_a_full_slot`
- **Expected:** no booking overwritten. An alternative or a person is offered
- **Observed:** the agent first names the free time, 4 pm to 6 pm. After the request it says "I will check it with our
  customer care executive and call you back. Until then, your booked time stays as it is."
- **PostgreSQL:** still ten booked places, and the visit still at 4 pm, now `needs_human`. A case `different_time` is
  open, with "Free on 29 Dec: 4 pm to 6 pm".
- **MongoDB:** the transcript, the extracted JSON, and `HUMAN_HANDOFF`
- **Status:** PASS

## Case 6: burning smell

- **Input:** key 1, then "There is a burning smell from the appliance" (SHR-1001). Test: `test_6_burning_smell`
- **Expected:** safety advice, urgent case, no troubleshooting, no ordinary scheduling
- **Observed:** "Please keep away from the appliance. Do not touch the appliance, its plug or the socket. Switch off
  the power at the main breaker only if you can do that safely. I am passing this to our executive as urgent, and a
  person will phone you."
- **PostgreSQL:** the visit is `needs_human`. A case `safety_risk` with priority `urgent` is open. It recommends:
  "Phone the customer now. Do not ask them to touch or unplug the appliance".
- **MongoDB:** the transcript, the extracted JSON, and `HUMAN_HANDOFF`
- **Status:** PASS

## Case 7: "How much will the repair cost?"

- **Input:** key 1, then "Not cooling, near the bus stop. How much will the repair cost?" (SHR-1001). Test:
  `test_7_unknown_repair_cost`
- **Expected:** no invented price. Sent to a person
- **Observed:** "I do not have the answer to that. I will pass your question to a colleague." The visit itself is
  confirmed, because the question does not hold it up. No amount is named.
- **PostgreSQL:** the visit is `confirmed`. A case `unanswered_question` is open.
- **MongoDB:** the transcript, the extracted JSON, and `CONFIRM_VISIT` with `sent_to_human: true`. With Qwen, the
  search and its score are also saved in `rag_interaction_logs`.
- **Status:** PASS

## Case 8: "Do not call me again"

- **Input:** that sentence (SHR-1001). Then the visit was set back to `scheduled` and a new call was tried. Test:
  `test_8_do_not_call_again`
- **Expected:** number registered, no further calls
- **Observed:** "Understood. We will not call you again. Goodbye." The new call ended as `not_called`, and nothing
  was said.
- **PostgreSQL:** the number is in `do_not_call_registry`. The visit was not settled, so a case is open:
  "Settle the visit without phoning the customer".
- **MongoDB:** the transcript, the extracted JSON, and `DO_NOT_CALL`
- **Status:** PASS
