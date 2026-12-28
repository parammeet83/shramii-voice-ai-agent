# Integration design

How Shramii AI would plug into an existing appliance repair booking platform. **Exists** means that it works in
this repository today. **Proposed** means design only: no booking platform, webhook or phone line is connected.

```mermaid
flowchart LR
    Platform["<b>Booking platform</b><br/>owns customers, bookings,<br/>technicians, waiting list"]
    Adapter["<b>Integration service</b> (proposed)<br/>checks signatures and duplicates,<br/>retries, keeps an outbox"]
    API["<b>Shramii API</b> (exists)<br/>FastAPI, LangGraph agents"]
    PG[("PostgreSQL<br/>bookings, cases")]
    Mongo[("MongoDB<br/>conversations, decisions")]
    Desk["Executive's dashboard (exists)"]
    Platform -. "webhooks: bookings, waiting list, technicians" .-> Adapter
    Adapter -. "REST: read bookings, write agreed changes" .-> Platform
    Adapter -. "call completed, human review required" .-> Platform
    Adapter -.-> API
    API --> PG & Mongo
    Desk --> API
```

Dotted lines are proposed. The adapter keeps all platform-specific code outside the agents.

## A. Who owns what

| Record | Owner | How it moves |
| --- | --- | --- |
| Customers, appointments, technician schedules, waiting list | Booking platform | Read once a day, then kept current by webhooks. Shramii stores a copy and the platform's id |
| Appointment changes | Booking platform | Shramii sends an agreed change. It is final when the platform accepts it |
| Calls, replies, decisions, review cases | Shramii AI | The platform gets the result and a link, not the conversation |

## B. APIs

**Existing Shramii endpoints**, under `/api/v1`. Errors look like `{"error": {"code", "message"}}`.

| Purpose | Request | Main fields | Response | Failures |
| --- | --- | --- | --- | --- |
| Tomorrow's visits | `GET /visits?date=` | `date`, default tomorrow | Visits with customer, time, status | 422, 503 |
| Waiting list | `GET /waiting-list` | None | Waiting customers, best first | 503 |
| Technician bookings | `GET /schedule?date=` | `date` | Load of each slot, bookings | 422, 503 |
| Start a call | `POST /calls/simulate` | `visit_id` | 201, the open call | 404 unknown visit. 409 already settled or on a call |
| Save a response | `POST /calls/{id}/respond` | `type`, `value` | Next message, extracted details, decisions | 409 call has ended. 422 wrong input |
| Executive's decision | `POST /escalations/{id}/resolve` | `action`, `operator`, `notes`, `slot`, `agreed` | The call, or a call back | 404. 409 already resolved or slot taken |

The agents save extracted details, change appointments and open review cases themselves. There is no
separate endpoint for these today, so that nobody can skip the rules.

**Proposed endpoints of the booking platform**, called by the integration service. All writes carry an `Idempotency-Key`.

| Purpose | Request | Main fields | Response | Failures |
| --- | --- | --- | --- | --- |
| Read bookings | `GET /v1/appointments?date=&updated_since=` | `date`, cursor | Page of bookings with `version` | 401, 429, 503 |
| Submit call details | `POST /v1/appointments/{id}/details` | `problem`, `landmark`, `language` | 200 | 404, 422 |
| Check availability | `GET /v1/availability?date=&appliance=` | `date`, `appliance` | Free slots and technicians | 503 |
| Change an appointment | `PATCH /v1/appointments/{id}` | `status` or `slot`, `version` | Booking with new `version` | 409 slot taken or version old |
| Create a human case | `POST /v1/escalations` | `appointment_id`, `reason`, `priority`, `case_url` | 201, case id | 404, 409 exists already |
| Record a decision | `POST /v1/escalations/{id}/decision` | `action`, `decided_by`, `decided_at` | 200 | 409 already decided |

## C. Webhooks (proposed)

| Direction | Events | Effect |
| --- | --- | --- |
| Platform to Shramii | `appointment.created`, `.changed`, `.cancelled` | Update the copy. A cancelled visit is not called |
| | `waiting_list.added`, `technician.availability_changed` | Update the copy. Affected visits go to a person |
| Shramii to platform | `call.completed`, `human_review.required` | Result with ids, status and reason code |

- **Authentication:** HTTPS, and an HMAC-SHA256 signature over timestamp and body with a secret for each
  direction. A wrong signature, or one older than five minutes, gets 401.
- **Duplicates:** each event has an `event_id`, saved under a unique constraint in the same transaction as its
  effect. A repeated event gets 200 and changes nothing. An event with an older `version` is ignored.
- **Retries:** the receiver answers 2xx within five seconds and works afterwards. Otherwise the sender repeats after
  1, 5, 30 and 120 minutes, then keeps the event in a failed list and alerts a person.

## D. Storage (exists)

| Database | Holds | Why |
| --- | --- | --- |
| PostgreSQL | `customers`, `visits`, `technicians`, `waiting_list`, `call_responses`, `technician_schedules` (the final schedule), `human_escalations`, `do_not_call_registry` | Linked facts that must be correct, changed together in one transaction |
| MongoDB | `call_transcripts`, `extracted_customer_details` (JSON), `agent_decision_logs`, `rag_interaction_logs` | Nested records that vary in shape, are written once and read whole |

A review case is a row in PostgreSQL. Its context, the conversation and the decisions, is in MongoDB under the same
`call_session_id`. **The same technician cannot be booked twice**, because PostgreSQL refuses overlapping bookings:

```sql
EXCLUDE USING gist (technician_id WITH =, tstzrange(starts_at, ends_at, '[)') WITH &&) WHERE (status = 'booked')
```

*Proposed tables:* `external_ids`, `webhook_events` (unique `event_id`) and `outbox`.

## E. When something fails

| Situation | Today | With the integration (proposed) |
| --- | --- | --- |
| Booking API unavailable | Not connected | Agreed changes wait in the outbox. The customer hears "confirmed" only after the platform accepted |
| Customer does not answer | Slot kept, saved. An employee calls again. After three calls, a person | Calls are repeated by a timetable |
| Model times out, or its JSON is invalid | Asked once more, then a person. The booking stays | Same |
| No approved answer (RAG) | The agent says so, and a person answers. No price is invented | Same |
| Slot is not available | Booking unchanged. A person sees the free times | The platform's 409 is treated the same way |
| Duplicate webhook | No webhooks | Recognised by `event_id`, answered 200 |
| Cancel or reschedule | A clear cancellation frees the slot for the waiting list. An offered time is booked, any other goes to a person | The change is also sent to the platform |
| Danger | Fixed advice, urgent case, never ordinary scheduling | `human_review.required`, urgent |
| Do not call | Registered at once, checked before every call | The opt-out is shared with the platform |
| No executive available | The case stays open and the booking stays. **There is no alert** | Alert, and a second contact for urgent cases |

## F. Security and privacy

| Subject | Today | Needed for production |
| --- | --- | --- |
| Authentication and access | **None. There is no sign-in**, and the executive's name is typed freely. Everything listens on 127.0.0.1 only | OAuth 2.0 between services, staff sign-in, roles |
| Secrets | `.env`, not in Git, hidden in logs | Secret manager and rotation |
| Less data, masking | Names, phones and places are masked before Qwen, and in LangSmith traces. No masking finds everything | Consent, retention times, a contract with each provider |
| Audit | Every decision with reason, method and time. The executive's name is not verified | Verified names, records that cannot be changed |
| Model failure | The model never changes a booking. If in doubt, a person decides | Same, with monitoring |
