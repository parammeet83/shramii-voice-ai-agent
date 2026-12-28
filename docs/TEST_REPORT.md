# Test report

Final tests of 28 December 2026, 3:02 to 3:24 PM, starting from commit `35bc86d`. Everything listed as passed was
run in that time on this computer. **No request was sent to Groq**, and the tests that change data used
separate test databases.

## Commands that anyone can repeat

Run them from `backend` or `frontend`. Run only one `pytest` at a time, because they share the test databases.

| Command | Before Phase 5 | Final |
| --- | --- | --- |
| `uv run python -m pytest` | 898 of 898 passed | 899 of 899 passed |
| `uv run python -m pytest tests/test_demo_guide.py` | | 1 of 1 passed, all nine scenarios |
| `uv run ruff check .` and `uv run ruff format --check .` | No findings | No findings |
| `uv run mypy` | No findings in 68 files | No findings in 68 files |
| `uv run python -m alembic check` | No difference | Not repeated, the models did not change |
| `uv run python -m scripts.evaluate_faq` | | The same as in Phase 3, see below |
| `npm run lint`, `npm run typecheck`, `npm run build` | Passed | Not repeated, the frontend did not change |
| `npm audit` | | 0 known vulnerabilities |

The virtual environment's Python was called directly, which runs the same commands as `uv run`.

### How well the search answers questions

| Questions | Answered correctly | Unknown questions passed to a person |
| --- | --- | --- |
| Five sets used while building the search | 93 of 95 | 95 of 95 |
| Later set, used for tuning ("second tuning 60") | 19 of 30 | 30 of 30 |
| **New wording, never used for tuning ("final 60")** | **8 of 30** | **28 of 30** |

The last row is the honest measure: most newly worded questions go to a person. Two of the 30 unknown
questions matched a wrong entry: "Has my payment gone through?", and a Hinglish question about a fine for not
being at home. This is the search alone, without the model.

## Browser and API scripts

These scripts are not in the repository. They used the production build with Chrome and Edge.

| Script | Model | Result |
| --- | --- | --- |
| The demo guide in the dashboard, with a restart of the backend | Off | 10 of 10 |
| API and database records | Stand-in | 26 of 26 |
| Agents, reviews, safety, do-not-call, voice | Stand-in | 45 of 45 |
| The same, and all pages at 1440, 768 and 375 pixels | Off | 77 of 77 |
| Two executives, misuse and wrong input | Off | 7 of 7 |
| Phase 4 workflow at 1440 and 375 pixels | Off | 24 of 24 |

## What was verified, and where

| Subject | Tests |
| --- | --- |
| PostgreSQL and MongoDB keep the data | API script, and the demo compared before and after a restart |
| Three agents and LangGraph workflow | `test_calls.py`, `test_recovery.py`, browser |
| RAG | `test_faq.py`, `evaluate_faq` |
| Hindi, Hinglish and English | `test_fallback.py`, `test_assignment_cases.py`, demo |
| Human escalation and executive decisions | `test_executive_review.py`, `test_booking_decisions.py`, browser |
| Two executives at once | Ten decisions at the same moment saved one. The second executive sees why |
| Free slots and double bookings | `test_scheduling.py`, API script |
| Electrical and gas danger | `test_safety_messages.py`, `test_danger_and_do_not_call.py`, browser |
| Do not call | `test_danger_and_do_not_call.py`, browser |
| Model unavailable, budget used up | `test_model.py`, API script |
| Desktop and phone width | Browser |

## Real Qwen

The real model was **not** tested in this phase. Its last test is in the
[Phase 3 report](PHASE_3_REPORT.md) and the
[stabilization report](PHASE_3_FINAL_STABILIZATION_REPORT.md). Eleven saved answers from it were
given to the current code, and the 18 assignment and benchmark tests passed. That is a replay, not a live test.

## Security checks

| Check | Result |
| --- | --- |
| `.env` is ignored, and was never committed | Yes |
| Keys, tokens and the real passwords from `.env` in the Git history | None |
| Ports 3000, 8000, 5433 and 27017 | All listen on 127.0.0.1 only |
| Paid model as a replacement | None. Only `groq` is accepted, and requests stop at the limit |
| Demo records | 14 fictional customers. Their numbers start with 0 after the country code and cannot be dialled |

## Failures during the tests

All were mistakes in the new demo test or its browser script, not in the application:

- The first ambiguous sentence was "It does not heat. The landmark is the school. Sometime after lunch, maybe."
  The agent did not trust it and asked again. Nothing was booked. The demo now shows that conversation as it is.
- The test expected nine conversations, but the demo calls eight customers.
- The browser script found the time twice in the page, because a second label is there for phones.

## Skipped

- Live Qwen, because it was not approved.
- LangSmith traces, because no key is set up. See
  [Architecture](ARCHITECTURE.md#langsmith-tracing-optional).
- A fresh installation. It was tested earlier today, and the dependency lists have not changed since.
- Docker Compose, because Docker is not installed here.
