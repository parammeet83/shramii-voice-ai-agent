# Phase 1 verification report

27 December 2026, on Windows 11. Every result below comes from a command that was run during this
audit. Anything not run is listed under Remaining limitations.

**The repository is ready for Phase 2.** The audit found nine problems. All nine are fixed, but the
two Docker health check changes could not be tested.

## Problems found and fixed

| # | Severity | Problem | How it was seen | Fix |
| --- | --- | --- | --- | --- |
| 1 | High | Bookings made at the same moment could fail with a database deadlock, and sometimes left a free slot empty. No slot was ever double-booked | One test failed once. A stress run of 300 rounds gave 293 deadlocks, and 5 rounds filled only one of two places | Schedule changes now take turns using a PostgreSQL lock. The same stress run gave no errors and two bookings in all 300 rounds |
| 2 | High | The dashboard, with customer names, phones and addresses, was open to other devices on the network | Opened from the computer's network address. The first report wrongly said only this computer could connect | The frontend listens on 127.0.0.1 only. The network address no longer connects |
| 3 | Medium | Extreme dates and page offsets caused error 500 | `date=9999-12-31` and a 20-digit offset | Both now return 422 with an explanation |
| 4 | Medium | A deactivated technician made a slot show more bookings than places, so free places were counted wrongly | 3 booked, 2 places | Free places are counted from active technicians without a booking |
| 5 | Medium | `start-all.ps1` reported success when another program held port 3000 or 8000. `-Docker` without Docker could carry on after an error | Code review, then a test with another web server on port 3000 | The script checks that the right program answers, and stops with a message if not |
| 6 | Low | A reversed, empty or zoneless time reached the database as an unexplained error, or was guessed | Called the booking code directly | Refused with a clear error before the database is used |
| 7 | Low | Errors 404, 405 and 422 did not use the documented error format | Compared live responses | All errors now share one format |
| 8 | Low | Tests could not start when the project was in a very long folder path, because a LangSmith plugin loaded itself | Clean copy in a long path | The plugin is switched off for tests |
| 9 | Low | Docker health checks could report ready while a database was still being created | Review of the Compose file | Changed to checks that only succeed on the final server. **Not tested** |

A booking at an unusual time would also have been missing from the schedule page. The page now
matches bookings by overlapping time.

## Tests executed

### Clean installation

| Test | Result |
| --- | --- |
| Install from a clean copy, following the README | Passed. No missing dependencies |
| Start without MongoDB installed | Stops, and names the install script |
| Migrations, demo data and checks on empty databases | Passed. 31 records added |
| Start with no `.env` | Stops, and names the missing settings |
| Lint, type check and production build | Passed |

### Backend

| Test | Result |
| --- | --- |
| Automated tests, Python 3.12 | 38 passed (27 before the audit) |
| Automated tests, Python 3.11 | 38 passed |
| New lock test against the old code | Failed, as it should |
| Ruff, mypy, migration matches models | Passed |

### Databases

| Test | Result |
| --- | --- |
| 10 visits tomorrow, 3 technicians, 4 waiting | Passed |
| 17 invalid changes sent directly as SQL | All refused by the right rule |
| Pressing 7 can be saved as a wrong key | Passed |
| MongoDB insert, read and delete | Passed |
| MongoDB document with an invalid channel | Refused |
| Hindi text saved and read back | Passed |
| Wrong or missing passwords, both databases | Refused |
| Demo reset with calls, escalations, an opt-out and a promoted customer present | Back to the starting state. Another customer's document was kept |
| Both servers killed without warning, then started again | Recovered. All 11 checks passed |

### Outages

| Test | Result |
| --- | --- |
| PostgreSQL stopped | Health 503, data requests 503, MongoDB still up. Recovered without restarting the backend |
| MongoDB stopped | Health 503, PostgreSQL pages kept working. Recovered without restarting the backend |
| Backend stopped | Pages show "This page could not load its data". Settings shows the API as offline |

### Dashboard, in Microsoft Edge

| Test | Result |
| --- | --- |
| 10 pages at 1440, 768 and 375 pixels: expected data, no console errors, no sideways scrolling | 30 of 30 passed |
| All 10 menu links, at desktop and phone size | Passed |

### Security

| Test | Result |
| --- | --- |
| Known vulnerabilities, npm and Python packages | None found |
| Database passwords in files Git would include, or in database logs | None found |
| Listening addresses of all four services | 127.0.0.1 only, after fix 2 |
| Requests from an unknown website origin | Not given permission to read responses |

## Failures

No test is failing now. The failures that led to the fixes are in the first table. One new test did
not detect the old deadlock on its own, so a second test was written that does.

## Remaining limitations

1. **Docker Compose has not been run**, because Docker is not installed on this computer. Only its
   file format and the existence of both images were checked.
2. **The API has no sign-in.** This is acceptable while it is limited to this computer, but not if
   it is ever hosted.
3. **The AI agents are not built.** `agents`, `graph`, `rag` and `utils` are empty on purpose, and
   the AI Calling, Conversations, Agent Activity and Integration Design pages say what is missing.
4. The demo visits do not move to a new day by themselves. Use `start-all.ps1 -ResetDemo`.
5. npm prints a warning that one lint plugin does not officially support ESLint 10. Linting works.
6. Only Windows was tested.
7. Nothing has been committed to Git yet.
