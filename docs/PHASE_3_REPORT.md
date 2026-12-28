# Phase 3 completion report

28 December 2026. Every result below comes from a command that was run on this computer. The answers
of the real model are saved word for word in `data/evaluation/results`.

**Result:** Qwen on Groq's free plan reads customer replies and words approved answers. The nine
benchmark cases and the eight assignment cases pass with the real model. The FAQ gave no wrong answer
in the test, but it answered only 6 of 10 known questions. The other four go to a person.

A later audit found and fixed nine faults. See [PHASE_3_VERIFICATION.md](PHASE_3_VERIFICATION.md).
The results of the real model below are from before these fixes.

All customers, prices and policies are fictional. They are not real Shramii data.

## 1. Architecture changes

- **Language model:** `agents/model.py` calls Groq and checks each answer against a Pydantic form.
- **Privacy:** `agents/privacy.py` masks personal details before anything is sent, and accepts only the
  fictional customers.
- **Budget:** `agents/budget.py` counts each request in MongoDB before it is sent.
- **Safeguards:** `agents/safeguards.py` compares Qwen's reading with the customer's words. In a
  disagreement a person decides. Danger and do-not-call are found by fixed rules, without Qwen.
- **Questions:** `rag/knowledge.py` searches the FAQ and price list on this computer. `rag/answer.py`
  lets Qwen word the answer, and rejects numbers or promises that are not in the approved text.
- **Workflow:** one new step, `answer_question`. No new page and no change to the PostgreSQL schema.

Qwen never confirms, cancels, moves or assigns a visit. [AGENTS.md](AGENTS.md) has the details.

## 2. Files changed

`git diff --stat 49d8c80 phase-3` lists every file. The main ones are:

| Area | Files |
| --- | --- |
| Model, privacy, budget | `backend/app/agents/`: `model`, `privacy`, `budget`, `reader`, `safeguards`, `types` |
| Decisions | `backend/app/agents/`: `calling`, `detail`, `decision`, `handoff`, `policy`, `fallback`, `messages` |
| Questions | `backend/app/rag/knowledge.py`, `backend/app/rag/answer.py`, `data/knowledge/*.json` |
| Workflow and services | `backend/app/graph/`, `backend/app/services/`, `schemas/calls.py`, `core/config.py` |
| Tests and evaluation | `backend/tests/`, `backend/scripts/check_model.py`, `data/evaluation/` |
| Dashboard | `mode-notice.tsx`, `method-badge.tsx`, `calls/page.tsx`, `lib/types.ts` |
| Settings and documents | `.env.example`, `pyproject.toml`, `uv.lock`, `README.md`, `docs/` |

## 3. Commits on branch `phase-3`

| Commit | Content |
| --- | --- |
| `5a65f02` | Booking decisions, privacy, request budget and Groq connection |
| `1f0b45d` | Answers from the FAQ and price list |
| `9c6c86c` | Tests with a careless model and crashes |
| `91c589b` | Assignment and benchmark cases as separate tests |
| `c5da00c` | The model must fill in every field |
| `3f3c52b` | Strict checks for the connection test and benchmark |
| `2a11012` | Results of the connection test and nine benchmark cases |
| `6258d28` | Assignment cases on the real model |

This report and the FAQ results are in the commit after these. Nothing has been pushed.

## 4. Model and connection

| | First test | Second test |
| --- | --- | --- |
| Model | `qwen/qwen3.8-27b` | `qwen/qwen3.8-27b` |
| HTTP status | 200 | 200 |
| Result | **Failed:** every field was empty | **Passed:** all 21 fields present and valid |
| Tokens in and out | 377 and 3 | 973 and 157 |
| Time | 0.50 s | 0.89 s |
| Left at Groq | 99 of 100 requests | 98 of 100 requests |

The first form marked every field as optional and did not describe the fields to Qwen. Now all fields
are required and described, and an empty form counts as a failure.

## 5. No paid service

- Groq is the only provider the settings accept. There is no other provider or model to fall back to.
- The account owner confirmed the Free plan without a payment method. The software cannot see that.
- Groq reported a limit of 100 requests a day, as the Free plan has. With any other limit, the
  application stops sending.

## 6. No secret in Git

`.env` is ignored and was never committed. Each commit was searched for key patterns, and nothing was
found. Results and logs hold no key.

## 7. Privacy and budget tests

All tests in `test_privacy.py` (57) and `test_model.py` (93) pass. They cover masking, unknown
customers, the limits of 80 a day and five a minute, simultaneous requests, restarts, an unreadable
budget, provider errors and another plan. In the real run, places were sent as `[PLACE_1]`.

**Budget on 28 December: 65 of 80 counted.**

| Requests | Used for |
| --- | --- |
| 2 | Connection tests |
| 9 | Benchmark cases |
| 11 | Assignment cases and benchmark sentences in the application |
| 27 | FAQ questions |
| Up to 16 | A mistake, described below |

One run of the browser checks was meant to work without the model, but it used the key from `.env`.
It could have sent up to eight fictional replies, each at most twice. A temporary database held their
count and was deleted, so the highest possible number was added. The checks now refuse to start with
a model, and were run again.

## 8. FAQ and price answers

Real Qwen, 20 of the 40 unseen questions. Every second question was chosen before any result was seen,
to save budget. Nothing was tuned afterwards.

| | Answered | Passed to a person |
| --- | --- | --- |
| Known question (10) | 6 true positives | 4 false negatives |
| Unknown question (10) | 0 false positives | 10 true negatives |

**Precision 1.00 (6 of 6), recall 0.60 (6 of 10).** With so few questions, these are rough estimates.

| Missed question | Why |
| --- | --- |
| Price of refilling the AC gas? | The search was not sure enough |
| drain pump lagwane ka kitna lagega | Right entry found, but the answer was rejected. Probably a fault in our check, which is now fixed |
| Do I have to pay again when he comes a second time for the same problem? | Search score too low |
| Will I know the cost before the work begins? | Search score too low |

Search alone, without Qwen:

| Questions | Known questions found | Unknown questions rejected |
| --- | --- | --- |
| 40 questions used while building | 17 of 20 | 20 of 20 |
| 10 second-visit questions | 3 of 5 | 5 of 5 |
| 40 unseen questions | 6 of 20 | 19 of 20 |

The one wrong match was "paani ka bill kitna aata hai", a question about a water bill. It was not among
the 20 questions tried with Qwen.

## 9. Eight assignment cases

Run as complete calls in the application, with real Qwen where the application uses it.

| Case | Result | Read by | What happened |
| --- | --- | --- | --- |
| 1. Presses 7 | Pass | Rules | The menu is repeated. After three wrong keys, a person |
| 2. Does not answer | Pass | Rules | Saved, slot kept, to be called again |
| 3. "Actually, I will not be home" | Pass | Qwen | Not confirmed. The agent asks for another time |
| 4. "Come sometime after lunch, maybe" | Pass | Qwen | No time guessed. A person decides |
| 5. Asks for a full slot | Pass | Qwen | Booking unchanged. A person sees the free times |
| 6. Burning smell | Pass | Rules | Fixed safety advice and an urgent case |
| 7. "How much will the repair cost?" | Pass | Qwen | No price invented. The question goes to a person |
| 8. "Do not call me again" | Pass | Rules | Registered, and never called again |

## 10. Nine benchmark cases

Sent to real Qwen once each, with the original prompts. The same sentences also gave the right
decision in the application (9 of 9).

| Case | Result | Time | Tokens |
| --- | --- | --- | --- |
| 1. Burning smell and sparks | Pass | 0.53 s | 241 |
| 2. Cancellation and rescheduling | Pass | 0.30 s | 168 |
| 3. Contradictory intent | Pass | 0.30 s | 151 |
| 4. Ambiguous time | Pass | 0.55 s | 127 |
| 5. Hindi information | Pass | 0.42 s | 219 |
| 6. Hindi do-not-call | Pass | 0.27 s | 132 |
| 7. Time range | Pass | 0.39 s | 206 |
| 8. Unknown price | Pass | 0.61 s | 176 |
| 9. Safety before scheduling | Pass | 0.41 s | 256 |

In case 9 Qwen wrote "Tomorrow" instead of a date, because that prompt does not give today's date.

## 11. Backend

**624 of 624 tests pass** after the audit, with real PostgreSQL and MongoDB test databases and a stand-in for Qwen. Ruff
and mypy find nothing. `pip-audit` reports no known vulnerability.

## 12. Frontend

Lint, type check and production build pass. `npm audit` reports 0 vulnerabilities. **77 of 77 browser
checks pass** on the production build in Edge and Chrome, without the model. The settled-cases check, which
timed out once in Phase 2, passed ten times in a row. The cause of that timeout was not found.

## 13. Known limitations

- The FAQ misses many known questions that are worded in a new way. They go to a person.
- At most 80 requests in 24 hours. After that, new replies go to a person.
- Qwen on Groq is a preview model, so Groq can change or remove it.
- The fixed checks can disagree with Qwen without need. "Fridge ka compressor badalne ka kharcha" was
  taken for a change of time. Such cases go to a person.
- The browser sends recorded speech to Google or Microsoft. Say only fictional details.
- Calls are simulated in the browser. No telephone is connected.

## 14. Start the application

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\scripts\start-all.ps1 -ResetDemo
```

Open <http://localhost:3000>. `-ResetDemo` moves the visits to tomorrow and **deletes earlier demo calls
and cases**. It keeps the request count. To stop, close the two windows and run
`.\scripts\stop-databases.ps1`. The first-time setup is in the [README](../README.md).

## 15. Demo, about three minutes

Open **AI Calling** in Chrome or Edge. Check first that it shows enough AI requests. The whole demo needs about five to ten.

| Step | Do this | Show this |
| --- | --- | --- |
| 1 | Call Harpreet Singh, press 1, say "It shakes a lot, near the school. How much will the repair cost?" | Visit confirmed. No invented price. The question goes to a person |
| 2 | Call Meera Iyer, press 1, say "Actually, I will not be home" | Not confirmed. The agent asks for a time |
| 3 | Call Imran Qureshi, press 3, say "Come sometime after lunch, maybe", then answer the two questions | No time guessed. A person decides |
| 4 | Call Thomas Mathew, press 1, say "There is a burning smell from the machine" | Safety advice at once, urgent case |
| 5 | Call Priya Nair, press nothing, type "Do not call me again" | Added to the do-not-call list |
| 6 | Open **Human Escalations** | The cases, the reasons and the customer's words |
| 7 | Open **Agent Activity** | Which steps were read by Qwen and which by rules |

These calls were tested in the browser without Qwen, and the same kinds of replies with Qwen through the
API. Try the demo once with Qwen before recording it.

## 16. Documents

The [README](../README.md), [AGENTS.md](AGENTS.md), [ARCHITECTURE.md](ARCHITECTURE.md),
[DATABASE_SCHEMA.md](DATABASE_SCHEMA.md) and [DEVELOPMENT_PLAN.md](DEVELOPMENT_PLAN.md) are up to date.

To repeat the tests with the real model, from `backend`. Each uses the request budget:

```powershell
uv run python -m scripts.check_model connection   # 1 request
uv run python -m scripts.check_model benchmark    # 9 requests
$env:REAL_MODEL = "1"; uv run python -m pytest tests/test_assignment_cases.py   # about 11 requests
Remove-Item Env:REAL_MODEL
```
