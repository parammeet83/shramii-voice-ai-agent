# Development plan

All five phases followed the owner's instructions.

## Phase 1: foundation (done)

Repository, both databases, migrations, double-booking protection, demo data, health checks,
read-only API, dashboard layout and documentation.

## Phase 2: three agents in LangGraph (done)

Calling, detail and decision agents in one graph, human handoff, optional language model with a
rule-based fallback, API, and the AI Calling, Conversations, Human Escalations and Agent Activity
pages, with spoken calls. See [PHASE_2_REPORT.md](PHASE_2_REPORT.md).

## Phase 3: language model and customer questions (done)

Qwen on Groq's free plan, privacy masking, a request budget, fixed safeguards, answers from an approved
fictional FAQ and price list, and the owner's booking and safety decisions. See
[PHASE_3_REPORT.md](PHASE_3_REPORT.md).

## Phase 4: dashboard and end-to-end workflow (done)

Numbers from the database, danger and do-not-call marks, call status and clear results of executive decisions.
See [PHASE_4_REPORT.md](PHASE_4_REPORT.md).

## Phase 5: final tests, documentation and demo (done)

Final tests, [demo guide](DEMO_GUIDE.md), [test report](TEST_REPORT.md) and
[known limitations](KNOWN_LIMITATIONS.md).

After Phase 5, the integration design, ten JSONL samples and the demo video were added. Both LangSmith traces, one
of a successful and one of a failed call, have been uploaded and publicly shared. See the [submission checklist](FINAL_SUBMISSION_CHECKLIST.md).

## Assignment test cases

All eight are handled and tested, also with the real model. See [PHASE_3_REPORT.md](PHASE_3_REPORT.md). Since
Phase 3, known prices are answered, and the cost of an unknown repair still goes to a person.
