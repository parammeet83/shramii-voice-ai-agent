# Development plan

Phases 1 to 3 followed the owner's instructions. The
split of phases 4 and 5 below is a proposal, and can be changed before each phase starts.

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

## Phase 4: complete the dashboard

Live updates without reloading, and a schedule view that shows changes.

## Phase 5: evidence and submission

1. LangSmith tracing, with one successful and one failed trace.
2. The one-page integration design and the flow diagram.
3. Ten JSONL fine-tuning samples in `data/training`.
4. Results document and a three-minute demo video.

## Assignment test cases

All eight are handled and tested, also with the real model. See [PHASE_3_REPORT.md](PHASE_3_REPORT.md). Since
Phase 3, known prices are answered, and the cost of an unknown repair still goes to a person.
