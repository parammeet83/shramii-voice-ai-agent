# Agents

Three agents work in one LangGraph graph. They share a typed state, `CallState` in
`backend/app/graph/state.py`, and the graph decides which agent works next.

| Agent | Job | Code |
| --- | --- | --- |
| Calling | Checks the do-not-call registry, plays the menu, reads the key or speech | `agents/calling.py` |
| Detail | Asks for the problem, landmark and time, and turns replies into JSON | `agents/detail.py` |
| Decision | Decides, changes the schedule, fills freed slots, hands cases to the customer care executive | `agents/decision.py`, rules in `agents/policy.py` |

`agents/handoff.py` holds the steps that work with the executive and call the customer back.

## The graph

```mermaid
flowchart TD
    start([Start]) --> check_registry
    check_registry -->|on the registry| done([End])
    check_registry --> play_menu --> wait_for_key[/wait_for_key/]
    wait_for_key --> read_key
    read_key -->|1 or 3| ask_details
    read_key -->|2, wrong key, no answer,<br/>do not call, danger| decide
    ask_details --> wait_for_reply[/wait_for_reply/]
    wait_for_reply --> read_details
    read_details -->|something is missing| ask_details
    read_details -->|all known, urgent,<br/>or call ended| decide

    decide -->|confirm, cancel, move| change_schedule
    decide -->|do not call| suppress_calls
    decide -->|wrong key| repeat_menu
    decide -->|person needed,<br/>or no answer| record_decision
    change_schedule -->|slot was just taken| decide
    change_schedule --> record_decision
    suppress_calls --> record_decision
    repeat_menu --> record_decision

    record_decision -->|wrong key| wait_for_key
    record_decision -->|a slot became free| fill_freed_slot
    record_decision -->|person needed| create_handoff
    record_decision --> finish_call
    fill_freed_slot --> record_decision
    fill_freed_slot -->|nobody suits,<br/>person needed| create_handoff
    fill_freed_slot -->|nobody suits| finish_call

    create_handoff --> executive_review[/executive_review/]
    executive_review -->|customer already agreed| apply_final_decision
    executive_review -->|call the customer back| start_callback
    start_callback -->|not possible| executive_review
    start_callback --> pending_customer_acceptance[/pending_customer_acceptance/]
    pending_customer_acceptance --> read_customer_answer
    read_customer_answer -->|accepted| apply_final_decision
    read_customer_answer -->|not accepted, no answer three times,<br/>or a personal call was announced| executive_review
    read_customer_answer -->|no answer yet, wrong key| pending_customer_acceptance
    apply_final_decision -->|not possible| executive_review
    apply_final_decision --> record_decision
    finish_call --> done
```

The slanted boxes are pauses. There the graph stops completely, with LangGraph's `interrupt`, and
its state is saved in PostgreSQL. It continues when an answer arrives, even after a restart.

| Step | What it does |
| --- | --- |
| `check_registry` | Ends the run without a call if the number is on the do-not-call registry |
| `play_menu` | Says the opening message |
| `wait_for_key` | Pause: waits for a key, speech, no answer or hanging up |
| `read_key` | Saves the response and works out what the customer wants |
| `ask_details` | Asks for everything at first, then only for what is missing |
| `wait_for_reply` | Pause: waits for the customer's reply |
| `read_details` | Turns the reply into JSON and combines it with what is known |
| `decide` | Reads the schedule and applies the rules. Changes nothing |
| `change_schedule` | Confirms, cancels or moves the visit in one transaction, then tells the customer |
| `suppress_calls` | Adds the number to the do-not-call registry |
| `repeat_menu` | Says the choices again after a wrong key |
| `record_decision` | Logs the decision and its reason in MongoDB |
| `fill_freed_slot` | Gives a freed slot to a suitable customer on the waiting list |
| `create_handoff` | Saves the case and tells the customer that someone will call back |
| `executive_review` | Pause: waits for the executive's decision |
| `start_callback` | Checks that the decision is possible, then calls the customer about it |
| `pending_customer_acceptance` | Pause: waits for the customer to press 1 or 2 |
| `read_customer_answer` | Accepts, or takes the answer back to the executive |
| `apply_final_decision` | Carries out the decision in one transaction |
| `finish_call` | Marks the call as ended |

## Rules that decide the route

They are checked in this order, in `agents/policy.py`:

1. **Danger**, such as a burning smell, smoke or a shock: a person, urgent.
2. **Do not call**: registry. If the visit was not settled yet, also a person.
3. **No answer**: keep the slot and call again. After three unanswered calls, a person.
4. **Wrong key**: ask again, up to three attempts, then a person.
5. **Cancel**: release the slot, then try the waiting list.
6. **Urgent, another location, unsupported, about another appliance, or not understood**: a person.
7. **No definite time**, such as "sometime after lunch, maybe": a person.
8. **A time the agent offered**: move the visit. **Any other time**, even a free one: a person.
9. **Confirmed**: confirm the visit.

"A person" is the customer care executive. The agent settles only answers it expected.

**Danger together with "do not call me again"** follows both rules. The number is registered first, the
customer hears the safety advice without a promise to call, and an urgent case is opened that says DO
NOT PHONE. Nobody is called again: no new call, call back or retry. The executive settles the case
without a phone call.

Only a clear cancellation cancels a visit. "No need to come" or "it is repaired already" goes to the
executive, because a wrong cancellation is worse than one more call.

The latest clear statement wins. "1" followed by "I will not be home" is a request to reschedule.
A question the system cannot answer, such as the price, goes to a person but does not hold up the
visit.

## The executive and the call back

On the Human Escalations page the executive sees what the customer said, what is free, and the
whole conversation. They can accept or reject the request, ask a question, propose another time, phone the customer
themselves, or propose cancelling. The agent calls the customer back, and the visit changes only if
the customer accepts. [EXECUTIVE_REVIEW.md](EXECUTIVE_REVIEW.md) describes the whole workflow.

## Language model and fallback

| Setting in `.env` | Example |
| --- | --- |
| `LLM_PROVIDER` | `openai`, `google_genai` or `anthropic` |
| `LLM_MODEL` | The model's name at that provider |
| `LLM_API_KEY` | Your key |

Install the provider's package too: `uv sync --directory backend --extra dev --extra openai`, or
`google` or `anthropic`. Then restart the backend.

The model reads free text, and chooses among waiting customers when several suit a slot. It never
decides about a booking directly. The rules do that, so a wrong reading cannot book a full slot or
hide a burning smell. Keyword checks for danger and do-not-call always run beside the model.

If an answer is invalid or the model fails, it is asked once more with the problem explained. If
that fails too, the fallback reader takes over and the call continues. The fallback matches known
Hindi, Hinglish and English phrases. It does not understand language, so unusual wording is often
"not understood" and goes to a person.

Every saved result says how it was made, and the dashboard shows it:

| `method` | Meaning |
| --- | --- |
| `language_model` | Made by the configured model |
| `fallback_no_model` | Read by the fallback, because no model is configured |
| `fallback_model_error` | Read by the fallback, because the model failed |
| `rules` | Fixed rules, which are used on purpose |
| `human` | Decided by a person |

With a model, the customer's reply is sent to the provider. The customer's name, phone number and
address are not, unless the reply contains them.

If `LANGSMITH_TRACING=true` and a LangSmith key is set, runs are traced there, **including the
customer's name and phone number**, which are part of the state. The demo data is fictional.

## Voice

On the AI Calling page the agent speaks its messages. The menu is answered on the keypad. After
that, the page listens after each question and sends the answer when the customer stops talking.
Typing always works too, and the **Voice** box turns speech off.

This uses the browser's own speech features, so it needs no key:

- Use Google Chrome or Microsoft Edge, and allow the microphone.
- **The browser sends the recorded speech to its maker's service**, Google or Microsoft, to turn it
  into text. It needs an internet connection. Our backend receives only the text.
- Set **I speak** to the language of the answer. It starts with the customer's language.
- A browser without a Hindi voice shows the agent's Hindi words but cannot say them.

Speech often arrives without punctuation, so the fallback reader first finds where a new subject
starts. The code is in `frontend/src/hooks/use-voice.ts`.

## What is saved where

| What | Where |
| --- | --- |
| State after every step | PostgreSQL, schema `langgraph`, managed by LangGraph |
| Every key press, reply and missed call, also in call backs | PostgreSQL, `call_responses` |
| Cases for a person | PostgreSQL, `human_escalations` |
| Conversation | MongoDB, `call_transcripts` |
| Extracted JSON | MongoDB, `extracted_customer_details` |
| Every choice with its reason | MongoDB, `agent_decision_logs` |

## Failures

- A step that loses its database connection is tried three times.
- If it still fails, the request returns 503 and the run stays at that step. Sending the same
  message again continues it, and so does **Continue** on the AI Calling page.
- If the process itself stops, the backend finishes interrupted calls when it starts again.
- A step may run twice after a failure. Fixed ids make sure that a slot is never given away twice.
- If a transcript wrongly says that a call is in progress, the next call to that customer corrects it.
- Bookings and logging are separate steps, so repeating the logging cannot repeat a booking.
- A second message for the same call at the same moment is refused with 409.

## API

All paths start with `/api/v1`. The running backend documents every field at `/docs`.

| Request | Purpose |
| --- | --- |
| `POST /calls/simulate` | Start a call. With `responses`, play a whole call at once |
| `POST /calls/{call_id}/respond` | Send the customer's next key or reply |
| `POST /calls/{call_id}/continue` | Return to an open call, and finish a step that a failure interrupted |
| `POST /agents/process` | Try one message. Shows the extraction and decision, and changes nothing |
| `GET /agents/status` | Model or fallback mode, the agents, and call counts |
| `GET /agents/runs/{run_id}` | The state of a run and every step it took. A run has its call's id |
| `GET /agents/decisions` | Latest choices by all agents |
| `GET /conversations` | Latest calls with transcripts and extracted details. `?active=true` lists those waiting for the customer |
| `GET /escalations` | Open cases with customer, visit, conversation and recommended action |
| `POST /escalations/{id}/resolve` | Give the executive's decision. With `agreed`, no call back |
| `POST /escalations/{id}/notes` | Add an executive's note |
| `GET /visits` | All visits on a day, including cancelled ones |

A customer response is one of `{"type": "key", "value": "1"}`, `{"type": "text", "value": "..."}`,
`{"type": "no_answer"}` or `{"type": "hang_up"}`.
