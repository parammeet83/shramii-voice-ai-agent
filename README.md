# Shramii AI

An appliance repair company has 10 visits booked for tomorrow, 3 technicians and 4 customers on a
waiting list. Shramii AI phones each customer to confirm, cancel or reschedule, collects the
details a technician needs, rebuilds the schedule, and hands unclear or urgent cases to a person.

All customers, technicians and phone numbers are fictional. The numbers start with 0 after the
country code, so they cannot be dialled.

**Status: a working prototype, not ready for production.** Calls are simulated in the browser, by voice or text. Watch the
[demo video](submission/Shramii_AI_Demo.mp4) (3:16.53, in the author's own voice), or try it with the [demo guide](docs/DEMO_GUIDE.md).
The [submission checklist](docs/FINAL_SUBMISSION_CHECKLIST.md) shows what is finished and what is not.

**The prices and policies are fictional sample data.** They are not real Shramii prices or policies.

## Architecture

```mermaid
flowchart LR
    Browser --> Next["Next.js dashboard<br/>port 3000"]
    Next --> API["FastAPI backend<br/>port 8000"]
    API --> PG[("PostgreSQL<br/>port 5433")]
    API --> Mongo[("MongoDB<br/>port 27017")]
    API --> Agents["LangGraph agents"]
    Agents --> PG
    Agents --> Mongo
    Agents -.->|masked text only| LLM["Qwen on Groq, free plan"]
```

| Folder | Contents |
| --- | --- |
| `frontend/` | Next.js, TypeScript, Tailwind CSS, shadcn/ui, Recharts |
| `backend/app/` | FastAPI application: `api`, `services`, `models`, `schemas`, `database`, `core` |
| `backend/app/agents`, `graph` | The three agents and the LangGraph workflow |
| `backend/app/rag` | Search in the FAQ and price list, and checked answers |
| `backend/migrations/` | Alembic migrations |
| `backend/scripts/` | Database setup, checks and local database control |
| `scripts/` | PowerShell shortcuts |
| `data/seed/` | Fictional demo data |
| `data/knowledge/` | Fictional prices, FAQ and the bilingual word list |
| `data/evaluation/` | Test cases and questions, and the results with the real model |
| `data/training/` | Ten example pairs for fine-tuning. No model was fine-tuned |
| `docs/` | Design, test results and reports |
| `submission/` | The demo video, and the integration design as a one-page PDF |
| `tools/` | Portable MongoDB and local database files. Not in git |

## How the agents work

| Agent | Job |
| --- | --- |
| Calling | Checks the do-not-call registry, plays the menu (1 confirm, 2 cancel, 3 reschedule), reads the key or speech |
| Detail | Turns the reply into checked JSON, asks for what is missing, answers questions |
| Decision | Confirms, cancels, moves, fills freed slots, or hands the case to a person |

- **LangGraph** connects them in one graph with a typed state. Conditional edges choose the next step, and wrong or incomplete
  answers loop back. The graph pauses for the customer and the executive, and its state is saved in PostgreSQL, so it
  continues after a restart. See the [workflow diagram](docs/AGENT_WORKFLOW.md).
- **LangChain** connects to Qwen on Groq's free plan and returns its answer as a Pydantic form. The model only reads and
  words text. **Fixed rules decide**, and find danger and do-not-call before the model is asked.
- **RAG** searches an approved FAQ and price list on this computer. Qwen words the answer from the entry it found, and code
  fills in the amounts. Without a clear match, a person answers.

[docs/AGENTS.md](docs/AGENTS.md) describes every step and rule.

## Why two databases

**PostgreSQL holds facts that must be correct.** Customers, visits, technicians, the waiting list,
call results and the schedule are linked to each other, and a wrong value means a technician at the
wrong door. PostgreSQL enforces those links, changes several rows in one transaction, and refuses a
second booking of the same technician's time even if the application has a bug.

**MongoDB holds records of what was said and decided.** A transcript is one nested document of any
length. The JSON taken from a reply varies with what the customer said, and each agent logs
different details. These records are written once, read whole, and change shape as the agents
improve, so fixed tables would only get in the way.

A `call_session_id` appears in both, so a call result can be matched with its transcript.

## How double booking is prevented

1. Every schedule change is one transaction and waits for the same lock, so changes happen one after the other.
2. An exclusion constraint in PostgreSQL refuses two bookings of one technician whose times overlap, whatever the code
   does. A test sends eight requests for one slot at the same moment.

Details are in [Architecture](docs/ARCHITECTURE.md).

## First-time setup (Windows PowerShell)

You need [Python 3.11+](https://www.python.org/), [uv](https://docs.astral.sh/uv/),
[Node.js 20.9+](https://nodejs.org/), and either Docker Desktop or an installed PostgreSQL 14+.
Run these from the project folder.

```powershell
# Allow scripts in this window only
Set-ExecutionPolicy -Scope Process Bypass

# Create .env with random database passwords
python backend\scripts\create_env.py

# Install backend and frontend dependencies
uv sync --directory backend --extra dev
npm install --prefix frontend

# Download portable MongoDB (about 770 MB). Skip this if you use Docker.
.\scripts\mongodb-install.ps1
```

## Start the application

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\scripts\start-all.ps1
```

To try the agents, open **AI Calling**, press **Call** beside a customer, press a key, then
answer aloud as that customer. Use Chrome or Edge, and allow the microphone. **Say only fictional
details.** Cases for a person appear under **Human Escalations**.

The script starts PostgreSQL and MongoDB, waits until both answer, applies migrations, adds missing demo
data, then opens the backend and the frontend in their own windows.

| Address | What it is |
| --- | --- |
| <http://localhost:3000> | Dashboard |
| <http://127.0.0.1:8000/docs> | API documentation |
| <http://127.0.0.1:8000/health> | Is the API running? |
| <http://127.0.0.1:8000/health/ready> | Are both databases reachable? Returns 503 if not |

To stop, close the backend and frontend windows, then run `.\scripts\stop-databases.ps1`.

**On a new day**, the demo visits are in the past. Move them to the new tomorrow with
`.\scripts\start-all.ps1 -ResetDemo`. This deletes the demo customers' calls and escalations.

**With Docker**, use `.\scripts\start-all.ps1 -Docker`, and stop with `docker compose down`.

### Start each part yourself

```powershell
.\scripts\mongodb-start.ps1
.\scripts\mongodb-stop.ps1

cd backend
uv run python scripts/local_databases.py start postgres   # or stop, or status
uv run python -m alembic upgrade head                     # migrations only
uv run python -m scripts.setup_databases                  # migrations, collections, demo data
uv run python -m app --reload                             # API

cd ..\frontend
npm run dev
```

## Check that it works

```powershell
cd backend
uv run python -m scripts.verify postgres   # counts, and a rejected double booking
uv run python -m scripts.verify mongodb    # insert, read and delete a test document
uv run python -m pytest                    # uses separate *_test databases. Run one at a time
uv run python -m pytest tests/test_assignment_cases.py   # the eight cases of the assignment
uv run python -m pytest tests/test_demo_guide.py   # the nine demo scenarios
uv run python -m scripts.make_traces       # both example traces, checked on this computer, not sent
uv run ruff check .
uv run mypy

cd ..\frontend
npm run lint
npm run typecheck
npm run build
```

## Configuration

Every setting is in `.env`, and [.env.example](.env.example) explains each one. The backend
connects to MongoDB with `MONGODB_URI`.

**To use Qwen:** create a Groq account on the free plan, without a payment method. Then fill in these
lines in `.env` and restart the backend. Without them, a keyword reader is used.

```
LLM_PROVIDER=groq
LLM_MODEL=qwen/qwen3.8-27b
LLM_API_KEY=your key
```

| Variable | Meaning |
| --- | --- |
| `POSTGRES_*`, `MONGO_*`, `MONGODB_*` | Addresses, names and passwords of the databases. `create_env.py` fills in the passwords |
| `API_HOST`, `API_PORT`, `CORS_ORIGINS`, `ALLOWED_HOSTS` | Where the API answers, and for whom. Keep `127.0.0.1` |
| `BUSINESS_TIMEZONE` | Decides what "tomorrow" is |
| `LLM_*` | The model, its key and the request limits. Only `groq` is accepted as provider |
| `RAG_MIN_SCORE` | How well a question must match an approved answer |
| `LANGSMITH_*` | Tracing, off. See [LangSmith setup](docs/LANGSMITH_SETUP.md) |

The application sends at most 80 requests in 24 hours and five a minute. When they are used up, typed and
spoken replies go to a person until requests are free again.

If you change a database password in `.env` after the first start, the existing database still has
the old one.

## Known limitations

- No telephone line, no sign-in, no backups. It must stay on one computer.
- Masking cannot find every name, and the browser's speech service hears everything. **Use fictional details only.**
- The free plan allows few requests, and the search misses many newly worded questions, which then go to a person.

The full list is in [known limitations](docs/KNOWN_LIMITATIONS.md).

## Documentation

**For the submission**

- [Submission checklist](docs/FINAL_SUBMISSION_CHECKLIST.md)
- [Demo video](submission/Shramii_AI_Demo.mp4) and its [script](docs/DEMO_VIDEO_SCRIPT.md)
- [Agent workflow diagram](docs/AGENT_WORKFLOW.md)
- [Integration design](docs/INTEGRATION_DESIGN.md), also as [one page PDF](submission/Integration_Design.pdf)
- [Results of the eight test cases](docs/ASSIGNMENT_TEST_RESULTS.md)
- [Ten training examples](data/training/README.md)
- [LangSmith traces](docs/LANGSMITH_SETUP.md): links to one successful and one failed run
- [Interview preparation](docs/INTERVIEW_PREPARATION.md)

**About the system**

- [Demo guide](docs/DEMO_GUIDE.md): nine scenarios with expected results
- [Architecture](docs/ARCHITECTURE.md), [agents](docs/AGENTS.md) and
  [executive review](docs/EXECUTIVE_REVIEW.md)
- [Database schema](docs/DATABASE_SCHEMA.md), with the schedule query and the human handoff query
- [Known limitations](docs/KNOWN_LIMITATIONS.md), [test report](docs/TEST_REPORT.md) and
  [development plan](docs/DEVELOPMENT_PLAN.md)

**Reports of the five phases**

- Phase 1: [report](docs/PHASE_1_REPORT.md), [verification](docs/PHASE_1_VERIFICATION.md)
- Phase 2: [report](docs/PHASE_2_REPORT.md), [verification](docs/PHASE_2_VERIFICATION.md)
- Phase 3: [report](docs/PHASE_3_REPORT.md), [verification](docs/PHASE_3_VERIFICATION.md),
  [stabilization](docs/PHASE_3_FINAL_STABILIZATION_REPORT.md),
  [final verification](docs/PHASE_3_FINAL_VERIFICATION.md)
- Phase 4: [report](docs/PHASE_4_REPORT.md), [verification](docs/PHASE_4_VERIFICATION.md)
- Phase 5: [verification](docs/PHASE_5_VERIFICATION.md)
