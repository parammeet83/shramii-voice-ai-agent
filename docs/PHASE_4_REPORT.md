# Phase 4 report: dashboard and end-to-end workflow

28 December 2026. Every result comes from a command that was run on this computer.

**Phase 4 passes its acceptance checkpoint, with the limitations below.** No request was sent to Groq.

## 1. Objective and starting point

The dashboard had to show and control the existing workflow, without a redesign. Work started from commit
`65ae71b`, which contains `b73015c`, with a clean working tree.

Most of the dashboard was already connected. Every page read the backend, calls ran through the three
agents, and the executive's decisions were saved and checked by the backend. These parts were missing:

| Missing | Added |
| --- | --- |
| Overview: confirmed, not answered, cancelled, urgent and do-not-call numbers | Eight cards from the database |
| Do-not-call mark only on the escalations page | A solid red "DO NOT CALL" mark on calls, customers, schedule, waiting list and escalations |
| Call page: status, address and reason for a human review | Shown in the call panel |
| Danger shown only as "Safety risk" | "ELECTRICAL DANGER" or "GAS DANGER" |
| No message after a settled case left the list | A message that stays at the top |
| A case could be missing from both escalation lists for one load | Fixed, see section 4 |

## 2. Pages and workflows

![Overview](images/phase-4-overview.png)

![Call with status, address, decision and details](images/phase-4-call.png)

![Escalations after a decision](images/phase-4-escalations.png)

![Escalations on a phone](images/phase-4-escalations-phone.png)

| Page | Endpoints under `/api/v1` | Service and data |
| --- | --- | --- |
| Overview | `GET /overview` | `queries`: visits, schedules, waiting list, escalations, do-not-call registry |
| AI Calling | `GET /visits`, `GET /conversations?active=true`, `GET /agents/status`, `POST /calls/simulate`, `POST /calls/{id}/respond`, `POST /calls/{id}/continue` | `calls` and the LangGraph workflow. PostgreSQL: visits, call responses, bookings. MongoDB: transcripts, details, decisions |
| Human Escalations | `GET /escalations`, `POST /escalations/{id}/resolve`, `POST /escalations/{id}/notes` | `reviews`, `scheduling`: escalations, decisions, notes, bookings. Transcripts from MongoDB |
| Technician Schedule, Customers, Waiting List | `GET /schedule`, `GET /customers`, `GET /waiting-list` | `queries`, PostgreSQL |
| Conversations, Agent Activity | `GET /conversations`, `GET /agents/decisions` | `activity`, MongoDB |

The browser never reaches a database or the API directly. The Next.js server calls FastAPI.

What the overview numbers mean:

- **Visits tomorrow** are the visits that are not cancelled.
- **Not answered yet** are visits without a decision by the customer.
- **Urgent** are open cases with the highest priority.
- **Do not call** counts phone numbers on the registry.

## 3. Rules

No booking, safety or do-not-call rule changed. The checks below went through the dashboard and compared
the result with the API:

- An accepted request changes nothing until the customer agrees in the call back.
- A full time slot is refused, and nothing is saved.
- A rejected request keeps the booking.
- A double click saves one decision.
- An opted-out customer has no call button, and the API refuses a call as well.

The danger label uses the rule that chooses the safety message. Smoke, sparks, fire and a burning smell
count as electrical, because the customer hears the electrical advice.

## 4. The case that could be missing

The page read open and settled cases at the same time. A case settled between the two reads could be in
neither list. The page now reads open cases first and settled ones second, and shows a case that is in
both as settled. A browser check settles a case exactly between the two reads and finds it once. A backend
test checks the two lists the page relies on.

## 5. Tests

| | Test | Result |
| --- | --- | --- |
| 1 | Backend suite, `python -m pytest` | 898 of 898 passed, 8 new |
| | Ruff, mypy, `alembic check` | No findings, no migration |
| 2, 3, 4 | `npm run lint`, `npm run typecheck`, `npm run build` | Passed |
| 5, 6 | Dashboard API and overview numbers, `tests/test_dashboard.py` and browser | Passed |
| 7 | Calling workflow, browser | Passed |
| 8, 9 | Escalations: accept, reject, clarify, other time, cancel, browser | Passed |
| 10 | Full and free time slots, browser and backend suite | Passed |
| 11, 12 | PostgreSQL and MongoDB records, API script | 26 of 26 passed |
| 13 | Danger and do-not-call marks, browser | Passed |
| 14 | Duplicate bookings and double clicks, backend suite and browser | Passed |
| 15 | Model unavailable, API script and browser with the model off | Passed |
| 16 | Budget used up, backend suite with a stand-in | Passed |
| 17 | Browser, new checks at 1440 and 375 pixels | 24 of 24 passed |
| | Browser, older checks with a stand-in for the model | 45 of 45 passed |
| | Browser, older checks with the model off | 77 of 77 passed |

All tests used separate test databases. The demo data was not changed. No live Qwen test was made. The
browser and API scripts are not in the repository.

**Failures on the way**

- Two of my test runs used the same test database at once and blocked each other. The repeated baseline
  run was therefore stopped. The baseline is the run of the same code shortly before: 890 of 890 passed.
- The "accept" check itself was wrong twice. First it asked for the time that was already booked, so the
  visit was confirmed. Then it asked for a time without a suitable technician, and the page showed "No
  suitable technician is free". Both answers were right. The check now uses a customer who can be moved.
- In one of those early runs, a click on the call page timed out. It did not happen again in five more
  desktop runs, and the cause is not known.

## 6. Files changed

- Backend: `api/routes/dashboard.py`, `schemas/dashboard.py`, `services/queries.py`,
  `tests/test_dashboard.py` (new)
- Pages: overview, escalations, customers, schedule, waiting list
- Components: `badges.tsx`, `call-desk.tsx`, `review-case.tsx`, `review-form.tsx`, `feedback.tsx` (new)
- `lib/api.ts`, `lib/types.ts`, and this report with four pictures

Not changed: agents, LangGraph workflow, Qwen settings, search, masking, budget, safety texts, prices, FAQ
texts, database schemas, navigation and dependencies. The README is unchanged, because the application is
started and used as before.

## 7. Known limitations

- A page shows the data from when it was loaded. It updates after your own action or a reload, not when a
  colleague changes something.
- With the model off, the keyword reader can put extra words into the landmark, as the picture of the call
  shows ("near City Mall the booked time is fine").
- The masking and search from Phase 3 have not been tried with the real Qwen.
- Calls are simulated, there is no sign-in, and this is a prototype, not a production system.

## 8. Commit

`feat: integrate dashboard with repair workflow`, on branch `phase-3`. A commit cannot contain its own
hash. `git log -1 --format=%h -- docs/PHASE_4_REPORT.md` shows the
latest commit of this report. A small second commit corrected two sentences in section 5. Nothing was pushed.
