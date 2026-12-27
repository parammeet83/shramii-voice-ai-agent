# Phase 1 completion report

27 December 2026, tested on Windows 11 with Python 3.12, Node.js 24, PostgreSQL 17.11 and
MongoDB 8.0.26.

This is the report from the end of the build. A later audit found and fixed nine problems. See
[PHASE_1_VERIFICATION.md](PHASE_1_VERIFICATION.md) for the current results.

Phase 1 works from start to finish without Docker. The Docker Compose file is included but has not
been run, because Docker is not installed on this computer.

## Run the application

First-time setup is already done on this computer. In Windows PowerShell:

```powershell
cd C:\Users\param\Desktop\MyProjects\shramii-voice-ai-agent
Set-ExecutionPolicy -Scope Process Bypass
.\scripts\start-all.ps1
```

On a later day, use `.\scripts\start-all.ps1 -ResetDemo` to move the demo visits to the new
tomorrow. To stop, close the backend and frontend windows and run `.\scripts\stop-databases.ps1`.
The README has the setup steps for another computer.

| | Address |
| --- | --- |
| Dashboard | <http://localhost:3000> |
| Backend | <http://127.0.0.1:8000> |
| API documentation | <http://127.0.0.1:8000/docs> |
| Database health | <http://127.0.0.1:8000/health/ready> |

## Tests and results

| Check | Result |
| --- | --- |
| Backend tests, on real databases | 27 passed |
| PostgreSQL: 8 tables, 10 visits tomorrow, 3 technicians, 4 waiting | Passed |
| PostgreSQL refuses a second booking inserted directly | Passed |
| Eight simultaneous requests for one slot with two technicians | Exactly 2 bookings |
| MongoDB: insert, read and delete a test document | Passed |
| MongoDB stopped while PostgreSQL runs | Health returned 503, and PostgreSQL pages kept working |
| Seed run again | 0 records added |
| Migration applied, reversed and applied again | Passed |
| All 10 dashboard pages | Status 200 |
| Start script from fully stopped databases | Passed |
| Ruff, mypy, ESLint, TypeScript, production build | No errors |
| Docker Compose | File is valid YAML. Not run |

## Files created

| Area | Files |
| --- | --- |
| Configuration | `.env.example`, `docker-compose.yml`, `.gitignore`, `.gitattributes` |
| Backend application | `backend/app`: settings, logging, models, database connections, scheduling, seeding, health and read-only API |
| Migrations | `backend/migrations`, one initial migration |
| Backend scripts | `create_env.py`, `local_databases.py`, `setup_databases.py`, `verify.py` |
| Tests | `backend/tests`: scheduling, seeding, API and MongoDB |
| Demo data | Four JSON files in `data/seed` |
| Frontend | `frontend/src`: 10 pages, layout, components and API client |
| Windows scripts | `scripts`: start everything, stop databases, and install, start and stop MongoDB |
| Documentation | `README.md` and `docs` |

The packages `agents`, `graph`, `rag` and `utils` exist but contain no code yet.

## Architecture decisions

- PostgreSQL prevents double booking with an exclusion constraint on technician and time range.
  Schedule changes take turns, so simultaneous requests cannot block each other.
- The technician is stored only in `technician_schedules`, so two tables cannot disagree.
- PostgreSQL holds linked facts that must be correct. MongoDB holds transcripts, extracted JSON
  and agent logs, whose shape varies.
- MongoDB and the project's PostgreSQL run from the `tools` folder without administrator rights.
  The PostgreSQL service already installed on port 5432 is not used.
- Pages that have no data yet say so. Nothing shown in the dashboard is invented.

More detail is in [ARCHITECTURE.md](ARCHITECTURE.md).

## Database summary

PostgreSQL: `customers`, `technicians`, `visits`, `technician_schedules`, `waiting_list`,
`call_responses`, `human_escalations`, `do_not_call_registry`.

MongoDB: `call_transcripts`, `extracted_customer_details`, `agent_decision_logs`,
`rag_interaction_logs`.

Columns, rules, indexes and the two demonstration queries are in
[DATABASE_SCHEMA.md](DATABASE_SCHEMA.md).

## Known issues

1. Docker Compose has not been run.
2. The API has no sign-in. The API and dashboard accept connections from this computer only. For
   the dashboard, this became true with the audit.
3. The demo visits do not move by themselves. Use `-ResetDemo` on a new day.
4. The integration design page lists its four sections but has no design yet.
5. The Git repository is initialised, but nothing has been committed.

## Next steps for Phase 2

1. Choose the language model provider and add its key to `.env`.
2. Build the calling agent as a text simulation, including wrong key, no answer and do-not-call.
3. Build the detail agent for Hindi and English replies.
4. Connect both in a LangGraph graph with shared state and conditional routing.
5. Save responses to PostgreSQL, and transcripts and extracted JSON to MongoDB.
6. Connect the AI Calling and Conversations pages.
