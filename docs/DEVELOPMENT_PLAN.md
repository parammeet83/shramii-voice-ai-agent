# Development plan

Phases 1 and 2 followed the owner's instructions. The
split of phases 3 to 5 below is a proposal, and can be changed before each phase starts.

## Phase 1: foundation (done)

Repository, both databases, migrations, double-booking protection, demo data, health checks,
read-only API, dashboard layout and documentation.

## Phase 2: three agents in LangGraph (done)

Calling, detail and decision agents in one graph, human handoff, optional language model with a
rule-based fallback, API, and the AI Calling, Conversations, Human Escalations and Agent Activity
pages, with spoken calls. See [PHASE_2_REPORT.md](PHASE_2_REPORT.md).

## Phase 3: customer questions

Write a short FAQ and price list, and answer questions from it. If the answer is not there, say so
and hand the question to a person. Save each question in `rag_interaction_logs`.

## Phase 4: complete the dashboard

Live updates without reloading, and a schedule view that shows changes.

## Phase 5: evidence and submission

1. LangSmith tracing, with one successful and one failed trace.
2. The one-page integration design and the flow diagram.
3. Ten JSONL fine-tuning samples in `data/training`.
4. Results document and a three-minute demo video.

## Assignment test cases

All eight are handled and tested. The results are in [PHASE_2_REPORT.md](PHASE_2_REPORT.md). Case 7
changes in Phase 3, when known prices can be answered.
