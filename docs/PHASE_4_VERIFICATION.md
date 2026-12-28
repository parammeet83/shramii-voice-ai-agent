# Phase 4 verification report

Audit of 28 December 2026, 2:41 to 2:53 PM, starting from commit `a3906a9`. Every result comes from a
command that was run during the audit, unless it says otherwise.

**Phase 4 is ready for the next phase.** One fault was found and fixed. No live Qwen test was made.

## Tests executed and actual results

| Test | Result |
| --- | --- |
| Backend suite | 898 of 898 passed |
| Ruff, mypy, `alembic check` | No findings |
| Frontend lint, type check, production build, after the fix | Passed |
| `npm ls`, `npm audit` | Nothing missing, 0 known vulnerabilities |
| Running application: 10 API routes, 5 wrong requests | 200 for each route, 422 or 404 for each wrong request |
| Overview of the running application against SQL | Same numbers |
| Demo records in both databases, reading only | 8 of 8 checks passed |
| API and database script with a stand-in for the model | 26 of 26 passed |
| Misuse and two executives at once, model off | 5 of 7, then 7 of 7 after the corrections below |
| Phase 4 browser checks at 1440 and 375 pixels, after the fix | 24 of 24 passed |
| Reviews, safety, do-not-call and agents in the browser with a stand-in, after the fix | 39 of 39 passed |
| Search for Groq keys in the Git history and browser files | None, and `.env` is not in Git |

The tests that change data used separate test databases.

## What was looked for

| | Finding |
| --- | --- |
| 1. Incomplete implementations | One, see the fault below |
| 2. Broken functionality | None other |
| 3. Missing dependencies | None |
| 4. Runtime errors | None |
| 5. Incorrect database operations | None. Ten decisions sent at once for one case saved one |
| 6. Security issues | None new. There is no sign-in, as documented |
| 7. Missing documentation | None |
| 8. Claimed but not working | "A message after an executive decision" was not true for a refused decision on a case that had left the list |

## Fault found and fixed

Two executives have the same case open and the first one settles it. The backend refused the second decision
correctly, but the case left the page together with the error message, so the second executive saw nothing.
The page now says at the top, in red: "Not saved for Imran Qureshi. This case is already resolved".

## Failures of the test script

- In its first run, the new script sent replies in a wrong format, so 5 of 7 checks failed. That run says
  nothing about the application.
- In its second run, one of the two failures was the script's own: it took the page's introduction for a
  call. The application had refused the call to the customer who had opted out.

## Remaining limitations

- The fix has no automatic test in the repository, because the frontend has no test setup. The browser
  scripts are not in the repository.
- Not repeated in this audit: the 77 browser checks with the model off, the voice checks and a fresh
  installation. The 77 checks and the voice checks passed earlier today, before this fix.
- A page shows a colleague's change only after your own action or a reload.
- The limitations in the [Phase 4 report](PHASE_4_REPORT.md) still apply. This is a prototype, not a
  production system.
