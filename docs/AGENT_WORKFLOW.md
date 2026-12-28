# Agent workflow

This is the workflow as it is implemented in `backend/app/graph/workflow.py`. One run of the LangGraph graph is
one call about one visit. [AGENTS.md](AGENTS.md#the-graph) shows the same graph with every single step.

```mermaid
flowchart TD
    Start([Start]) --> Visits["Dashboard lists tomorrow's visits<br/>GET /visits. An employee presses Call"]
    Visits --> Registry{"On the do-not-call<br/>registry?"}
    Registry -->|yes| NotCalled([Not called])

    subgraph Calling["Calling agent"]
        Registry -->|no| Menu["Play the menu: 1 confirm,<br/>2 cancel, 3 reschedule"]
        Menu --> Key[/"PAUSE: customer's response"/]
        Key --> Classify{"What was<br/>chosen or said?"}
    end

    subgraph Detail["Detail agent"]
        Ask["Ask for problem,<br/>landmark and time"] --> Reply[/"PAUSE: customer's reply,<br/>typed or spoken"/]
        Reply --> Safe{"Fixed rules: danger<br/>or do not call?"}
        Safe -->|no| Json["Reply becomes structured JSON.<br/>Qwen with masked text, or keyword reader"]
        Json -->|something is missing| Ask
        Json -->|asks a question| Rag["RAG: search FAQ<br/>and price list"]
        Rag -->|then continue| Ask
    end

    Classify -->|1 or 3| Ask
    Classify -->|asks a question| Rag

    subgraph Deciding["Decision agent: fixed rules, no model"]
        Decide{"Check technician<br/>availability and decide"}
        Decide -->|confirm, cancel,<br/>offered time| Change["Change the schedule in one<br/>transaction. If the slot was<br/>just taken, decide again"]
        Change --> Decide
        Change --> Record["Record the decision<br/>and its reason"]
        Decide -->|do not call| Suppress["Add the number<br/>to the registry"] --> Record
        Record -->|a slot became free| Fill["Give it to the<br/>waiting list"] --> Record
    end

    Classify -->|2, no answer, wrong key,<br/>danger, do not call| Decide
    Safe -->|"yes: skips the model"| Decide
    Json -->|all known, or the model failed| Decide
    Rag -->|all known| Decide
    Decide -->|no answer, or a<br/>person is needed| Record
    Decide -->|wrong key, up to twice| Repeat["Say the menu again"] --> Record
    Record -->|after a wrong key| Key

    subgraph Human["Human in the loop"]
        Case["Open a case. Danger: fixed<br/>advice first, case is urgent"] --> Review[/"PAUSE: executive decides"/]
        Review -->|agent calls back| Accept[/"PAUSE: customer accepts?"/]
        Accept -->|no, or three<br/>unanswered calls| Review
        Review -->|customer already agreed| Final["Carry out the decision<br/>in one transaction"]
        Accept -->|yes| Final
        Final -->|not possible any more| Review
    end

    Record -->|person needed| Case
    Final --> Record
    Record -->|settled| Finish([Final outcome of the call])

    Record -.-> Mongo[("MongoDB: transcript, JSON,<br/>decisions, questions")]
    Change -.-> PG[("PostgreSQL: visits, schedule, responses,<br/>cases, registry, graph state")]
```

Slanted boxes are pauses. The graph stops there with LangGraph's `interrupt`, and continues when an answer
arrives, even after a restart. Dotted lines show storage. In fact almost every step saves something: LangGraph
writes the state to PostgreSQL after each one.

## State

All agents share one typed state, `CallState` in `backend/app/graph/state.py`.

| Part | Examples |
| --- | --- |
| Who and when | `customer_id`, `visit_id`, `service_day` |
| Conversation | `conversation_history`, `last_input`, `conversation_language`, `invalid_attempts` |
| What the customer wants | `customer_choice`, `intent`. The latest clear statement wins |
| Details | `extracted_details` (the JSON), `possible_slots`, `time_is_vague`, `safety_risk`, `pending_question` |
| Result | `decision`, `decisions`, `scheduled_slot`, `freed`, `handoff`, `escalation_id` |

## Conditional edges

| After | Function | Next |
| --- | --- | --- |
| `check_registry` | `calling.after_registry` | Menu, or end without a call |
| `read_key` | `calling.after_key` | Ask for details, answer a question, or decide |
| `read_details` | `detail.after_reply` | Ask again, answer a question, or decide |
| `answer_question` | `detail.after_question` | Back to the conversation, or decide |
| `decide` | `decision.after_decide` | Change the schedule, do not call, repeat the menu, or record |
| `change_schedule` | `decision.after_change` | Record, or decide again if the slot was taken |
| `record_decision`, `fill_freed_slot` | `decision.after_record`, `after_fill` | Wait for a key, waiting list, handoff, or finish |
| `executive_review`, `start_callback`, `read_customer_answer`, `apply_final_decision` | in `agents/handoff.py` | Executive, customer, or final decision |

## Overrides and fallbacks

- **Danger comes first.** Fixed rules find it before the model is asked. The advice is fixed text, no ordinary
  scheduling follows, and an urgent case is opened.
- **Do not call** is also found by fixed rules. If danger is mentioned too, both rules apply: the number is
  registered, and the urgent case says DO NOT PHONE.
- **The model fails, or disagrees with the fixed checks:** nothing is guessed. The booking stays, and a person gets
  the customer's own words.
- **No model is configured:** a keyword reader fills in the JSON. Questions then go to a person, because
  only the model may word an approved answer.
- **A database connection is lost:** the step is tried three times, then the run waits at that step.

## Differences from the plan in the assignment

| Plan | Implementation | Reason |
| --- | --- | --- |
| Retrieving the appointments is a step of the graph | The dashboard reads them. Each visit gets its own run | One failed call cannot stop the others |
| The system calls all customers by itself | An employee presses Call. Calls are simulated | No telephone line is connected |
| No answer leads to a retry | The slot is kept, and the employee calls again. After three calls, a person | There is no timer |
| Save everything at the end | Saved after each step | Nothing is lost if the program stops |
