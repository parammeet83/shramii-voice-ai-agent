# Phase 2 completion report

27 December 2026. Every result below comes from a command that was run on this computer.

The calling, detail and decision agents work in one LangGraph graph, from the first menu to a
person's decision. **No real language model has been used yet**, because no provider or key is
configured. All live calls ran in the fallback mode. The language model path was tested with a
stand-in model, and with the real OpenAI package and an unreachable server.

The agents, graph, routing, steps and API are described in [AGENTS.md](AGENTS.md).

A later audit found and fixed ten groups of problems. The current test results and limitations are in
[PHASE_2_VERIFICATION.md](PHASE_2_VERIFICATION.md).

## Change after the first live test

In a live voice test, a customer said the booked time was 4 to 6 and asked to change it to 10 to 12.
The agent confirmed 4 to 6. The fallback reader used only the first time it found and did not know
the word "change". It also saved the landmark as "near". Both are fixed, and that exact sentence is
now a test.

The owner then set a new rule, which replaces the earlier behaviour of offering other times:
**anything the agent did not expect goes to the customer care executive**, and the agent calls the
customer back about the decision. [EXECUTIVE_REVIEW.md](EXECUTIVE_REVIEW.md) describes the result.

## Sample successful run

Sunita Pawar presses 3, then replies: "Mere fridge mein cooling nahi ho rahi hai. Mera ghar City
Mall ke paas hai. Mujhe shaam 4 se 6 baje ka time chahiye."

```json
{
  "appliance_type": "refrigerator",
  "problem_description": "Mere fridge mein cooling nahi ho rahi hai",
  "address_landmark": "City Mall ke paas",
  "preferred_time_slot": "evening",
  "urgency_level": "normal",
  "language": "hi",
  "confidence": 0.8,
  "missing_fields": [],
  "requires_human": false
}
```

Decisions:

1. `RESCHEDULE_VISIT`: "The customer chose evening on 2026-12-29, which the agent offered"
2. `ASSIGN_WAITLIST_CUSTOMER`: "First on the waiting list by priority, then by the longest wait"

Steps: check_registry, play_menu, wait_for_key, read_key, ask_details, wait_for_reply,
read_details, decide, change_schedule, record_decision, fill_freed_slot, record_decision,
finish_call.

The Hindi example in the instructions asks for 10 to 12, which touches two slots and is not a time
the agent offered. The agent does not choose. It sends the wish to the executive.

## Sample failed run

MongoDB was stopped while a customer was on a call, and the customer then pressed 2 to cancel.

1. The request returned 503, `database_unavailable`. The visit was still scheduled, and the
   customer was not told it was cancelled.
2. MongoDB was started and the same key was sent again.
3. The saved run continued: `CANCEL_VISIT`, then `ASSIGN_WAITLIST_CUSTOMER`.

The same test with PostgreSQL stopped gave the same result.

## Tests

| Check | Result |
| --- | --- |
| All backend tests at that time | 202 passed |
| The 38 tests from Phase 1, unchanged | 38 passed, included above |
| The eight assignment cases and a cancellation, in the real dashboard with Edge | Passed |
| Executive decides, agent calls back, customer refuses, executive phones, case settled | Passed in Chrome |
| Another location, accepted by the customer, saved as the new address | Passed in Chrome |
| Page reloaded in the middle of a call | The call continued |
| 10 pages at three screen sizes, and all menu links | 32 of 32 passed |
| Six identical replies at the same moment | One accepted, five refused |
| Six calls to one customer at the same moment | One started, five refused |
| MongoDB or PostgreSQL stopped during a call | Safe failure, then continued |
| OpenAI package with an unreachable server | Fallback used after 4 seconds |
| Voice conversation in English and Hindi, with a simulated microphone | Passed |
| Nothing heard, blocked microphone, hanging up, leaving the page | Passed. The microphone turns off |
| Real speech recognition in Chrome, with a recorded English sentence | Transcribed correctly and handled |
| Real speech recognition in Edge, in the automated test browser | Failed with a network error |
| Ruff, mypy, ESLint, TypeScript | No errors |

Test coverage asked for: confirmation, cancellation and rescheduling routes, wrong key, no answer,
contradictory replies, human handoff, saved state and model fallback. All are in
`backend/tests/test_calls.py`, and the Hindi and English examples are in `test_fallback.py`.

### The assignment's eight cases, as the system handles them today

| # | Customer | Result |
| --- | --- | --- |
| 1 | Presses 7 | Menu repeated. After three wrong keys, a person |
| 2 | Does not answer | Saved. Slot kept, to be called again |
| 3 | Presses 1, then "Actually, I will not be home" | Treated as a reschedule |
| 4 | "Come sometime after lunch, maybe" | A person, with "perhaps afternoon" noted |
| 5 | Asks for a full slot | The executive, with the free times listed. Then a call back |
| 6 | Burning smell | Told to keep away and not to touch it. Urgent case for a person |
| 7 | "How much will the repair cost?" | Question sent to a person, visit still confirmed |
| 8 | "Do not call me again" | Number registered and never called again |

## Changes to the Phase 1 database

Nothing was removed. Three additions, each needed by this phase:

- `human_escalations` has three more columns (`recommended_action`, `human_call_at`,
  `customer_update`) and five more allowed reasons.
- LangGraph's own tables are in a separate PostgreSQL schema, `langgraph`, so paused calls survive
  a restart.
- `call_transcripts` has an index that allows only one call in progress per visit.

## Known limitations

1. No real language model has been tested. Its reading quality is unknown until a key is set.
2. The fallback knows common phrasings only. Unusual wording often goes to a person.
3. Unanswered calls are saved, but the next attempt is started by hand. There is no scheduler.
4. Calls are simulations in the browser, by voice or text. No real phone is used.
   Speech was not tested with a live microphone or with real Hindi speech.
5. Questions about prices are passed to a person, because the FAQ search belongs to Phase 3.
   The `rag_answer` field exists and stays empty.
6. Docker Compose has still not been run, and the API still has no sign-in.

## Next steps for Phase 3

The Phase 3 instructions decide the scope. Based on the assignment, what remains is:

1. Write a short FAQ and price list, and answer questions from it. Fill `rag_answer`, save each
   question to `rag_interaction_logs`, and pass unknown answers to a person.
2. Set a language model key and compare its readings with the fallback's.
3. Record one successful and one failed LangSmith trace.
4. Write the one-page integration design and ten JSONL training samples.
