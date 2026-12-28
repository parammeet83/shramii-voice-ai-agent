# Agents

Three agents work in one LangGraph graph. They share a typed state, `CallState` in
`backend/app/graph/state.py`, and the graph decides which agent works next.

| Agent | Job | Code |
| --- | --- | --- |
| Calling | Checks the do-not-call registry, plays the menu, reads the key or speech | `agents/calling.py` |
| Detail | Asks for the problem, landmark and time, turns replies into JSON, and answers questions | `agents/detail.py`, `rag/` |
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
    read_key & read_details -->|asks a question| answer_question
    answer_question --> ask_details & decide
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
| `answer_question` | Answers from the approved FAQ and price list, or passes the question on |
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

**No more calls and no service wanted** in one reply: the number is registered and the visit is
cancelled at once, without a case for a person.

**"Cancel this and arrange another day"** goes to the executive. The visit and its slot stay booked
until a new day is agreed.

Only a clear cancellation cancels a visit. "No need to come" or "it is repaired already" goes to the
executive, because a wrong cancellation is worse than one more call.

The latest clear statement wins. "1" followed by "I will not be home" is a request to reschedule.
A question the system cannot answer, such as the cost of an unknown repair, goes to a person but does not hold up the
visit.

## The executive and the call back

On the Human Escalations page the executive sees what the customer said, what is free, and the
whole conversation. They can accept or reject the request, ask a question, propose another time, phone the customer
themselves, or propose cancelling. The agent calls the customer back, and the visit changes only if
the customer accepts. [EXECUTIVE_REVIEW.md](EXECUTIVE_REVIEW.md) describes the whole workflow.

## Language model

Qwen, on the free plan of Groq, reads spoken and typed replies and puts approved answers into words.
It never decides anything. Without a key, a keyword reader is used, and the page says so.

| Setting in `.env` | Value |
| --- | --- |
| `LLM_PROVIDER` | `groq`. No other provider is accepted, because it could cost money |
| `LLM_MODEL` | `qwen/qwen3.8-27b` |
| `LLM_API_KEY` | Your key. Never put it in chat or in Git |
| `LLM_DAILY_REQUEST_BUDGET` | `80` in any 24 hours |
| `LLM_REQUESTS_PER_MINUTE` | `5` |

Keep the Groq account on the free plan, without a payment method. Restart the backend after a change.

### What happens to a reply

1. **Danger and do-not-call** are found by fixed rules. Then the model is not asked at all.
2. **Personal details are masked** by `agents/privacy.py`: name, phone, address, places, PIN code,
   identity numbers, email, UPI and links. "Near City Mall" is sent as "near [PLACE_1]", and the real
   words are put back on this computer. Every word that `agents/names.py` does not know as ordinary
   is hidden too, because it might be a name. If something personal may remain, nothing is sent. No
   check knows every name, so only the fictional customers in `data/seed` may be used.
3. **The budget** in `agents/budget.py` takes a place in MongoDB before each request, also for a
   repeat. The count survives restarts and `-ResetDemo`. If it cannot be read, nothing is sent. If
   Groq reports another daily limit than the free plan's, requests stop.
4. **Qwen fills in a form**, checked with Pydantic. An invalid answer is asked for once more.
5. **Fixed checks** in `agents/safeguards.py` compare the form with the words. Clock times, dates and
   cancellations must agree. An opt-out, a refusal or a yes counts only if the fixed rules find it too.
   A problem, landmark, new address or other request must come from the customer's own words. They
   also decide which appliance was named, and a question that Qwen missed is added.

If a step fails, or the checks disagree, the visit stays unchanged. The executive gets the customer's
own words and the reason. The keyword reader never replaces a failed model.

| `method` | Meaning |
| --- | --- |
| `language_model` | Read or worded by Qwen, and checked |
| `rules` | Fixed rules, which are used on purpose |
| `fallback_no_model` | Read by keywords, because no model is configured |
| `fallback_model_error` | The model failed or was disputed, so a person decides |
| `human` | Decided by a person |

### Questions about prices and policies

`answer_question` searches `data/knowledge` on this computer: eight prices and twelve FAQ entries, in
English and Hindi. **All of them are fictional sample data, not real Shramii prices or policies**, and
the agent says so with every answer.

- The score is 0.6 for words and 0.4 for three-letter pieces (TF-IDF), and must reach 0.45.
- The question must contain every subject an entry requires, and none that it does not cover.
- Different spellings are made equal. A question with a word that is unknown to the search gets no answer.
- Qwen's English version is searched together with the customer's words. Both must fit the same entry.
- Two entries with almost the same score mean that the question is unclear.
- Qwen sees markers such as `[PRICE_1]` instead of numbers. Code fills in the amounts.
- An answer with a number, a promise, or words that are not in the entry is rejected. So is one that
  turns a "no" of the entry into a "yes", or the other way round.

A question without a clear answer goes to a person and does not hold up the visit.

### Trying the real model

`uv run python -m scripts.check_model benchmark` runs the nine benchmark cases. `connection`,
`replies` and `faq` are the other parts. They use the same budget, and save their results in
`data/evaluation/results`. `python -m scripts.evaluate_faq` measures the search alone and sends nothing.

LangSmith tracing is off. If it is switched on, `agents/tracing.py` hides everything that is not known to be harmless. See
[LANGSMITH_SETUP.md](LANGSMITH_SETUP.md).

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
| Questions, answers and scores | MongoDB, `rag_interaction_logs` |
| Requests to the model in the last 24 hours | MongoDB, `model_usage` |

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
