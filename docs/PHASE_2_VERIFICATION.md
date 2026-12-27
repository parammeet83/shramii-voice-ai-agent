# Phase 2 verification report

28 December 2026. An audit of everything built in Phase 2, including the executive review workflow.
Every result comes from a command run on this Windows computer. Nothing from Phase 3 was started.

**Verdict: ready for Phase 3, with the limitations below.** The audit found ten groups of problems,
although all 229 existing tests passed. All ten are fixed, and 317 tests now pass. The largest
remaining risk is that no language model has been tried, so replies are still read by fixed rules.

## Problems found and fixed

| # | Problem | Effect | Fix |
| --- | --- | --- | --- |
| 1 | 14 of 66 trial phrases were read as a yes, such as "come next week", "after 7 pm only", "come to my sister's house" and "I felt current when I touched it" | The booked time was confirmed although the customer asked for something else. One was a danger | The reader knows calendar dates, "earlier" and "later", times outside working hours, instructions, and more words for danger. What it does not expect goes to the executive |
| 2 | "I don't want it at 4" and "I don't want to cancel" counted as cancelling | The visit could be cancelled by mistake | Only a clear cancellation cancels. "No need to come" goes to the executive |
| 3 | "Yes, but at 4 pm", said at the menu instead of pressing a key, lost the time. In a call back, "yes, but on Friday" counted as a yes | Wrong confirmation | Both are kept and go to the executive |
| 4 | A call could stay "in progress" forever if MongoDB failed while the call was ending, or the process stopped at the start | That customer could never be called again | The next call corrects the record first |
| 5 | If the process stopped just after changing the schedule, the freed slot was forgotten, or its new customer was not logged. An agreed decision could not be sent again | A free slot was never offered. A case could not be finished | Repeated steps give the same result, and interrupted calls are finished when the backend starts |
| 6 | A call still open at midnight used the new day | The visit moved to the wrong day | The call keeps the day it is about |
| 7 | Replies of about 500 to 1,000 characters | Error 500, and the call could not be opened again | Each field is cut to its limit. The whole reply stays in the transcript |
| 8 | A null character in a text | Error 500 | Refused with 422 |
| 9 | The API and the dashboard answered to any host name | A hostile website could reach them through the visitor's browser | Only `127.0.0.1` and `localhost` are accepted. See `ALLOWED_HOSTS` |
| 10 | Three packages were used but not declared, open calls beyond the latest 50 had no button, and `scripts.verify` failed after normal use of the app | Fragile installation, a call back that could not be answered, a false alarm | Declared, listed separately, and corrected |

## Tests executed

| Test | Result |
| --- | --- |
| Install in an empty folder by following the README | Passed. Repeated for the backend after the fixes |
| Upgrade a Phase 1 database that holds data, then go back | Passed |
| All backend tests, here and in the separate copy | 317 passed |
| The 38 tests from Phase 1, files unchanged | 38 passed, included above |
| 66 trial phrases, before the fixes | 52 as expected, 14 wrongly confirmed |
| The same 66 phrases, after the fixes | 66 as expected |
| 88 further phrases, not used for the first round of fixes | First run: 72 as expected, 12 wrongly confirmed. After more fixes: 81 as expected, 1 wrongly confirmed. The other 6 reached the executive under another category or unnecessarily |
| Stop after each step of 7 kinds of call, then continue, 58 stops | 13 wrong results before the fixes, 0 after |
| End the process with a customer's cancellation half done, then start the backend | The call was finished and the slot given to a waiting customer |
| MongoDB failing at the end of a call, a call that never began, a call open at midnight | Failed before, passed after |
| 14 invalid requests | One error 500 before, none after |
| 40 requests at the same moment, and the same key sent four times to 9 calls | No errors. Each key was accepted once |
| Requests under another host name, to the API and the dashboard | Accepted before, refused after |
| Records in both databases after the browser tests: double bookings, visits without a booking, cases or transcripts missing | No differences |
| `scripts.verify`: connections, tables, double booking refused, insert, read and delete | All 11 checks passed |
| 10 pages at three screen sizes, and all menu links, in Edge | 32 of 32 passed |
| The eight assignment cases and a cancellation, in Edge | All passed |
| Executive review workflow, in the browser | 11 of 11 passed |
| Voice in English and Hindi, silence, blocked microphone, hanging up, with a simulated microphone | 6 of 6 passed. Two first failed because the test script looked for an old label |
| Known vulnerabilities, `pip-audit` and `npm audit` | None, also after the three packages were declared |
| Ruff, mypy, ESLint, TypeScript, migration check, production build | No errors |

The new permanent tests are in `test_recovery.py` and `test_unexpected_replies.py`.

## Not tested

- A real language model. No provider is chosen, as you asked. The model path was tested only with
  a stand-in.
- A live microphone, and real spoken Hindi.
- Docker Compose, because Docker is not installed on this computer.

## Remaining limitations

1. **The fixed rules do not understand language.** They can still miss an unusual request. Known
   example: "the guard will not let him in" is saved as part of the problem and the visit is
   confirmed. A language model is the real solution.
2. The rules are now more careful, so some harmless replies go to the executive. Example: "it was
   repaired in 2020 but now does not heat".
3. There is no sign-in. Anyone at this computer can act as an executive, so do not put the
   dashboard on a network.
4. Calls are simulated in the browser. Unanswered calls are not repeated by themselves.
5. Price questions go to a person until the FAQ is added in Phase 3.
6. A call that is continued after midnight still says "tomorrow" in some sentences. The visit itself
   is on the right day.
7. On a new day the demo visits must be moved with `start-all.ps1 -ResetDemo`.
