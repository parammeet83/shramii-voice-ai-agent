# Database schema

The tables are defined in `backend/app/models` and created by `backend/migrations`. The MongoDB
collections are defined in `backend/app/database/mongo.py`.

## PostgreSQL

```mermaid
erDiagram
    customers ||--o{ visits : books
    customers ||--o{ waiting_list : "waits in"
    customers ||--o{ human_escalations : "is subject of"
    customers |o--o{ do_not_call_registry : "opted out"
    visits ||--o{ technician_schedules : "is allocated by"
    technicians ||--o{ technician_schedules : "is booked in"
    visits ||--o{ call_responses : receives
    visits |o--o{ human_escalations : raises
    human_escalations ||--o{ executive_decisions : "is decided by"
    human_escalations ||--o{ escalation_notes : "has"
    visits |o--o| waiting_list : "is created from"
```

| Table | Purpose | Main rules |
| --- | --- | --- |
| `customers` | Name, phone, language, address, landmark | Phone is unique and in international format. Language is `en` or `hi` |
| `technicians` | Name, employee code, appliance skills | At least one skill, and only known appliance types |
| `visits` | Appliance, problem, time, status, priority | Unique reference. End is after start |
| `technician_schedules` | Which technician attends which visit, and when | No overlapping bookings per technician. One active booking per visit |
| `waiting_list` | Appliance, preferred date and slot, priority | A customer can wait once at a time. `scheduled` requires a linked visit |
| `call_responses` | One row per customer response in a call | Unique order within a call. `no_answer` has no key or text |
| `human_escalations` | Cases handed to a person, with a summary, a recommended action, the time of a personal call, and the answer to the call back | `resolved` requires a resolution time and a completed review |
| `executive_decisions` | Each decision on a case, its proposal, and the result of the call back | A proposed time has a start and an end |
| `escalation_notes` | Executives' notes on a case | Deleted with the case |
| `do_not_call_registry` | Numbers that must not be called | Unique by number. Survives deletion of the customer |

Every table has a UUID primary key and a creation time (`joined_at`, `responded_at` or
`requested_at` where that says more). Rows that change also have `updated_at`. All times are stored
with a time zone.

LangGraph keeps the state of each call in its own tables, in a separate schema named `langgraph`.
The library creates and manages them, so they are not part of our models or migrations.

### Indexes

- `visits`: customer, start time, and status with start time
- `technician_schedules`: visit, technician with start time, plus the exclusion constraint's index
- `waiting_list`: customer, and status with joining time
- `call_responses`: outcome, and visit with response time
- `human_escalations`: customer, visit, and creation time for unresolved cases only
- `do_not_call_registry`: customer

### Time slots

| Code | Time |
| --- | --- |
| `morning` | 9:00–11:00 |
| `late_morning` | 11:00–13:00 |
| `afternoon` | 14:00–16:00 |
| `evening` | 16:00–18:00 |

Three technicians and four slots give 12 places. The demo data fills 10. Both morning slots are
full, and one place is free in the afternoon and one in the evening.

### Query: tomorrow's schedule by technician

```sql
SELECT t.full_name AS technician,
       to_char(s.starts_at AT TIME ZONE 'Asia/Kolkata', 'HH24:MI') AS starts,
       to_char(s.ends_at   AT TIME ZONE 'Asia/Kolkata', 'HH24:MI') AS ends,
       v.reference,
       c.full_name AS customer,
       v.appliance_type,
       v.status
FROM technician_schedules s
JOIN technicians t ON t.id = s.technician_id
JOIN visits v      ON v.id = s.visit_id
JOIN customers c   ON c.id = v.customer_id
WHERE s.status = 'booked'
  AND (s.starts_at AT TIME ZONE 'Asia/Kolkata')::date
      = (now() AT TIME ZONE 'Asia/Kolkata')::date + 1
ORDER BY t.full_name, s.starts_at;
```

## MongoDB

Every document has `call_session_id`, `customer_id`, `visit_id` (may be null) and `created_at`.
Validators require the fields below and allow others.

| Collection | Required fields | Indexes besides `_id` |
| --- | --- | --- |
| `call_transcripts` | `channel`, `turns` (speaker, text, time) | call session (unique), visit and time, time, one call in progress per visit |
| `extracted_customer_details` | `source_text`, `extracted` | call session, visit and time |
| `agent_decision_logs` | `agent`, `decision`, `reason`, `sent_to_human` | call session and time, visit and time, sent to human and time |
| `rag_interaction_logs` | `question`, `answered` | call session, answered and time |

An example `agent_decision_logs` document, shortened:

```json
{
  "call_session_id": "5b0c4c0e-0d1c-4a57-9a43-3f0f6f0f7a11",
  "customer_id": "0c0a4f0e-6b0e-5b7e-8f43-1f7a5f2b9d10",
  "visit_id": "9d3f7a52-1f7c-5c0b-a1de-7b1c2e4f6a88",
  "created_at": { "$date": "2026-01-05T10:15:00Z" },
  "agent": "decision",
  "decision": "HUMAN_HANDOFF",
  "reason": "Possible danger: There is a burning smell from the machine",
  "method": "rules",
  "sent_to_human": true
}
```

`model_usage` is one more small document. It holds the time, purpose and tokens of each request to the
language model in the last 24 hours, and no customer data. `-ResetDemo` does not change it.

### Query: cases sent to a human

```javascript
db.agent_decision_logs.find({ sent_to_human: true }).sort({ created_at: -1 })
```

The collection is empty until the first call.

## Demo data

`data/seed` holds 14 customers, 3 technicians, 10 visits and 4 waiting-list entries. Each record's
id is calculated from its phone number, employee code or reference, so running the seed again finds
the existing rows. It adds what is missing and leaves changed rows alone.
