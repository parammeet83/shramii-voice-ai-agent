# Architecture

## Backend layers

```mermaid
flowchart TD
    api["api: HTTP routes, errors, request logging"] --> services
    services --> graph_["graph: LangGraph workflow and state"]
    graph_ --> agents["agents: calling, detail, decision"]
    agents --> services
    services["services: scheduling, queries, seeding, health"] --> models
    services --> database
    models["models: SQLAlchemy tables"] --> core
    database["database: connections, MongoDB collections"] --> core
    core["core: settings, enums, time slots, errors, logging"]
```

Services never import from `api`. The call service runs the graph, and the agents use the
scheduling, waiting-list and record services, so there is one way to change a booking. The agents
are described in [AGENTS.md](AGENTS.md).

There is no repository layer. SQLAlchemy already separates queries from the database, and a second
wrapper would add files without adding protection.

## Booking a technician safely

The rule "one technician, one visit at a time" lives in PostgreSQL, not only in Python:

```sql
EXCLUDE USING gist (
    technician_id WITH =,
    tstzrange(starts_at, ends_at, '[)') WITH &&
) WHERE (status = 'booked')
```

This refuses any two booked rows with the same technician and overlapping times. A plain unique
constraint on the start time would miss a 10:00 booking that overlaps one at 9:00. The `[)` range
excludes the end, so 9–11 and 11–1 can follow each other.

`allocate_visit` in `backend/app/services/scheduling.py` works with that rule:

1. Wait for the schedule lock, a PostgreSQL advisory lock released when the transaction ends.
   Schedule changes happen one at a time.
2. Open a savepoint and release the visit's current booking.
3. List active technicians who can repair the appliance and are free, least busy first.
4. Insert a booking. If the constraint still rejects it, because other code wrote to the table,
   try the next technician.
5. If nobody is free, undo the savepoint. The visit keeps its original booking, and the caller gets
   `SlotUnavailableError`.

The caller owns the transaction. A test sends eight requests for one slot at the same moment,
with two technicians, and expects exactly two bookings. Another checks that schedule changes take turns.

The lock is needed as well as the constraint. PostgreSQL checks an exclusion constraint after
inserting, so two simultaneous inserts can each wait for the other. The Phase 1 audit measured
this: without the lock, no slot was ever booked twice, but requests often failed with a deadlock.
Transactions that change the schedule must be short, and must never wait for a model or a customer.

A second rule, a partial unique index, allows only one active booking per visit.

## Decisions

| Decision | Reason |
| --- | --- |
| Synchronous database code | FastAPI runs these routes in a thread pool. It is simpler to read and debug than async, and fast enough for this load |
| Technician stored only in `technician_schedules` | One source of truth. A `technician_id` on `visits` could disagree with it |
| Released bookings are kept | They show how the schedule changed, and no longer block the technician |
| Text columns with CHECK constraints instead of PostgreSQL enums | Adding a value later is an ordinary migration |
| Ids shared between databases are strings in MongoDB | Readable in exported documents |
| MongoDB validators check only key fields | Bad records are refused, and agents can still add fields |
| Health check signs in to MongoDB | A plain ping succeeds even with the wrong password |
| API starts when a database is down | `/health/ready` can then say which one |
| Dashboard fetches data on the Next.js server | The browser never needs the API address |
| One lock for all schedule changes | Three technicians do not need parallel booking, and one lock is easy to reason about |
| Migrations folder is `migrations/`, not `alembic/` | A folder named `alembic` can be confused with the library |

## Configuration and secrets

`backend/app/core/config.py` reads `.env` and checks it at startup. Database passwords have no
default, so a missing one stops the app. Passwords and keys are held as secret values, which are
hidden when printed. No endpoint returns them.

Both databases listen on `127.0.0.1` only. The API has no sign-in, so it must not be exposed to a
network as it is. The dashboard shows the same data, so it also
listens on `127.0.0.1` only.

Both refuse requests for host names that are not in `ALLOWED_HOSTS`. Otherwise a hostile website
could point its own name at this computer and reach them through the visitor's browser. The API reads
the setting from `.env`, and the dashboard from its own environment, such as `frontend/.env.local`.

The API key of the language model is read only by the backend. It is never sent to the browser or
written to a log. Error messages from the provider are reduced to their type and status, because the
full text could repeat what a customer said.

## Logging

Every request gets an id, returned in the `X-Request-ID` header and attached to each log line
written during the request. Set `LOG_FORMAT=json` for machine-readable logs.

## Running without Docker

`backend/scripts/local_databases.py` starts both databases without Docker or administrator rights.
PostgreSQL uses the programs of an installed PostgreSQL, but its own data folder and port 5433.
MongoDB is the official portable build, checked against its published checksum and limited to a
256 MB cache. Both use the same settings as Docker Compose, so the application does not know which
one is running.
