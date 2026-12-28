# Phase 5 verification report

Audit of 28 December 2026, 4:21 to 4:38 PM, starting from commit `c3dd8f6`. Every result comes from a command
that was run during the audit, unless it says otherwise. No request was sent to Groq or LangSmith.

**Everything that Phase 5 claims to work does work. Four small faults were found and fixed.** The project is
ready to be submitted as a prototype, but parts of the assignment are still not written, see below.

## Tests executed and actual results

| Test | Result |
| --- | --- |
| README followed on a fresh copy: settings file, installation, new databases, start script | Works, exit code 0 |
| Backend suite in the project | 899 of 899 passed |
| Backend suite in the fresh copy, with Python 3.14 | 899 of 899 passed |
| Ruff, mypy, `alembic check` | No findings |
| `scripts.verify postgres` and `mongodb` | 11 of 11 passed |
| Frontend lint, type check, build, in the fresh copy | Passed |
| `npm audit` | 0 known vulnerabilities |
| Demo guide in the fresh copy's dashboard, then a restart with `start-all.ps1` | 10 of 10 passed |
| API and database script with a stand-in for the model | 26 of 26 passed |
| Browser: agents, reviews, safety, do-not-call, two executives, misuse | 46 of 46 passed |
| Demo setting `LLM_PROVIDER=` with the project's real `.env` | The model is not used |
| LangSmith instructions, with an invented key and a stand-in server on this computer | Traces are sent, and calls continue when the server is gone |
| Records in both demo databases, reading only | 8 of 8 checks passed |
| Links and file names in all documents | No broken link |
| Search for keys in the Git history | None, and `.env` was never committed |
| `stop-databases.ps1` in the fresh copy | Stopped only its own databases |

The fresh copy used other ports, so its start script was changed to dashboard port 3002. MongoDB's program files
were copied instead of downloaded again.

## What was looked for

| | Finding |
| --- | --- |
| 1. Incomplete implementations | Integration design and ten fine-tuning samples are not written. LangSmith has no real key. No demo video |
| 2. Broken functionality | None |
| 3. Missing dependencies | None |
| 4. Runtime errors | None |
| 5. Incorrect database operations | None |
| 6. Security issues | None new. There is no sign-in, as documented |
| 7. Missing documentation | None for what exists |
| 8. Claimed but not working | Two sentences, faults 2 and 3 |

## Faults found and fixed

1. `npm install` changed a file that is in Git, because `package-lock.json` still had an old project name.
2. The demo guide said the calling page shows how many requests were used. It shows how many are left.
3. The architecture document said an EU account of LangSmith is not supported. It works with a Windows variable,
   which is now described.
4. The note in `data/training` said the samples "will be added". It now says that they are not written.

## Failures

No test of the application failed.

## Remaining limitations

- Integration design, fine-tuning samples, LangSmith traces and the demo video are open. The first two need the
  owner's decision.
- `.env` has a three-digit placeholder as LangSmith key. It must be replaced before tracing is switched on.
- A trace contains names, phone numbers and the conversation without masking. This was seen in the test.
- Not repeated in this audit: the voice checks, all pages at three widths and the Phase 4 script. They
  passed earlier today, and the application's code has not changed since.
- Not tested: live Qwen, a real LangSmith account, Docker, and the MongoDB download.
- All others are in [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md).

## Next phase

Phase 5 was the last planned phase. The repository is clean and ready for the open parts, or for submission.
