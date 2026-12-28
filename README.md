# Shramii AI

An appliance repair company has 10 visits booked for tomorrow, 3 technicians and 4 customers on a
waiting list. Shramii AI phones each customer to confirm, cancel or reschedule, collects the
details a technician needs, rebuilds the schedule, and hands unclear or urgent cases to a person.

All customers, technicians and phone numbers are fictional. The numbers start with 0 after the
country code, so they cannot be dialled.

**Status: Phase 3 of 5.** The calling, detail and decision agents work, as a simulated call by voice
or text. Qwen on Groq's free plan reads replies and answers questions from an approved FAQ and price
list. Fixed rules decide about bookings, danger and do-not-call. See
[docs/DEVELOPMENT_PLAN.md](docs/DEVELOPMENT_PLAN.md).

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
| `data/training/` | Fine-tuning samples, added in a later phase |
| `docs/` | Architecture, database schema and development plan |
| `tools/` | Portable MongoDB and local database files. Not in git |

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
uv run python -m pytest                    # uses separate *_test databases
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

The application sends at most 80 requests in 24 hours and five a minute.
[docs/AGENTS.md](docs/AGENTS.md) explains how replies are masked and checked.

If you change a database password in `.env` after the first start, the existing database still has
the old one.

## Documentation

- [Agents](docs/AGENTS.md): the graph, routing rules, language model and API
- [Executive review](docs/EXECUTIVE_REVIEW.md): what happens when a customer asks for something else
- [Architecture](docs/ARCHITECTURE.md)
- [Database schema](docs/DATABASE_SCHEMA.md), with the schedule query and the human handoff query
- [Development plan](docs/DEVELOPMENT_PLAN.md)
- [Phase 1 report](docs/PHASE_1_REPORT.md) and [verification report](docs/PHASE_1_VERIFICATION.md)
- [Phase 2 report](docs/PHASE_2_REPORT.md) and [verification report](docs/PHASE_2_VERIFICATION.md)
- [Phase 3 report](docs/PHASE_3_REPORT.md), with a demo script, and
  [verification report](docs/PHASE_3_VERIFICATION.md) and
  [final stabilization report](docs/PHASE_3_FINAL_STABILIZATION_REPORT.md), checked by a
  [final verification](docs/PHASE_3_FINAL_VERIFICATION.md)
