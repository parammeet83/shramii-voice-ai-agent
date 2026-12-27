# Development plan

Phase 1 was specified in detail. The split of phases 2 to 5 below is a proposal that covers the
rest of the assignment, and can be changed before each phase starts.

## Phase 1: foundation (done)

Repository, both databases, migrations, double-booking protection, demo data, health checks,
read-only API, dashboard layout and documentation.

## Phase 2: calling and detail agents

1. Choose a model provider, and add its LangChain package and key.
2. Define the LangGraph state: call session, visit, customer, responses, extracted details.
3. Build the calling agent as a text simulation: "Press 1 to confirm tomorrow's visit, 2 to cancel,
   3 to reschedule." Handle a wrong key and no answer. Check the do-not-call registry first.
4. Build the detail agent. Turn Hindi or English replies into a Pydantic model with the problem,
   landmark and preferred slot, and mark unclear values as unclear instead of guessing.
5. Save each response to `call_responses`, and transcripts and extracted JSON to MongoDB.
6. Add endpoints to run a simulated call, and connect the AI Calling and Conversations pages.
7. Add rule-based extraction for use without a model key, clearly labelled as such.

## Phase 3: decision agent and customer questions

1. Build the decision agent on `allocate_visit` and `release_visit`: confirm, cancel, move, and
   fill freed slots from the waiting list, with a one-line reason for each choice.
2. Route unclear and urgent cases to `human_escalations`, with a LangGraph human handoff.
3. Write a short FAQ and price list, and answer questions from it. If the answer is not there, say
   so and hand the question to a person.

## Phase 4: complete the dashboard

Live schedule changes, resolving escalations, agent activity with reasons, and transcripts.

## Phase 5: evidence and submission

1. Automated tests for the eight assignment cases below.
2. LangSmith tracing, with one successful and one failed trace.
3. The one-page integration design and the flow diagram.
4. Ten JSONL fine-tuning samples in `data/training`.
5. Results document and a three-minute demo video.

## Assignment test cases

| # | Customer behaviour | Already supported by Phase 1 | Planned in |
| --- | --- | --- | --- |
| 1 | Presses 7 | `invalid_key` outcome | Phase 2 |
| 2 | Does not answer | `no_answer` outcome | Phase 2 |
| 3 | Presses 1, then says "Actually, I will not be home" | Several ordered responses per call | Phases 2 and 3 |
| 4 | "Come sometime after lunch, maybe" | `unclear` outcome and escalation reason | Phases 2 and 3 |
| 5 | Asks for a slot that is full | Both morning slots are full, and the service refuses them | Phase 3 |
| 6 | Reports a burning smell | `safety_risk` reason and `urgent` priority | Phase 3 |
| 7 | "How much will the repair cost?" | `unanswered_question` reason and question log | Phase 3 |
| 8 | "Do not call me again" | Do-not-call registry | Phase 2 |
