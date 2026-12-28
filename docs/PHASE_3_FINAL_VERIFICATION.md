# Phase 3 final verification report

28 December 2026. Audit of commit `b73015c`, after the
[final stabilization](PHASE_3_FINAL_STABILIZATION_REPORT.md). Every result comes from a command that was
run on this computer.

**The repository is ready for the next phase, with the limitations below.** The audit found six faults in
the new privacy masking and fixed them. One small fault on a page remains.

No request was sent to Groq. A stand-in replaced the model, so the masking and the FAQ search have still
not been tried with the real Qwen.

## Failures and fixes

| | Fault | Effect | Fix |
| --- | --- | --- | --- |
| 1 | A reply that ended in "[" and a word, such as "fridge not cooling [zubeda" | The call stopped with an unexpected error (status 500) | Only real markers are skipped |
| 2 | An unknown name after "[", or in brackets | **The name would have been sent to Groq** | The same fix |
| 3 | An unknown name after an apostrophe, such as "'zubeda" | The same | Only real endings such as "'s" are ignored |
| 4 | A phone number split by a comma, "98765, 43210" | The same | New patterns, also for any number with five or more digits |
| 5 | Names of two letters ("om"), and names split by dots ("zu.be.da") | The same | They are checked like other words |
| 6 | 1,000 spaces in a reply took half a second to check | Slow | Long gaps are shortened first |

The stabilization report said that every unknown word is hidden. Because of faults 2, 3 and 5 that was not
true. It is now, except for single letters, two-character codes such as "4E" and names that are also
ordinary words.

A browser check about settled cases failed in 2 of 7 runs with the model off. It had two causes:

- The check did not wait until the case was saved. This was corrected, and it then passed in every run.
- The Human Escalations page reads open and settled cases separately. If a case is settled between the
  two, it can be missing from both lists until the page is loaded again. The records in the database are
  right. This was **not** fixed, because pages must not change in this phase.

## Tests and results

| Test | Result |
| --- | --- |
| Fresh copy: install, import, 874 tests, frontend install and build | Passed, no missing dependency |
| Backend suite after the fixes, 16 new tests | 890 of 890 passed |
| Ruff, mypy, `alembic check` | No findings |
| Frontend lint, types and production build | Passed |
| API and database records, stand-in | 26 of 26 passed |
| Browser, stand-in | 45 of 45 passed |
| Browser, model off | 77 of 77 passed, after the failure above |
| 250 calls with random, invented model answers | No wrong confirmation, cancellation, move or opt-out, and nothing invented was saved |
| 40,000 random texts around a name | No leak and no crash |
| 219 difficult personal sentences | 1 leak, already known ("lal bahadur school") |
| 59 tricky price questions | No wrong price. "Drain pump repair price" gets the replacement price, and the answer says so |
| FAQ evaluation | The same numbers as in the stabilization report |
| Replay of 11 saved Qwen answers, not a live test | 18 of 18 passed |
| Records of the demo databases, 8 rules | No contradiction |
| `scripts.verify` for both databases | Passed. PostgreSQL refused a double booking |
| `pip-audit` and `npm audit` | No known vulnerabilities |
| Keys in the whole Git history | None. `.env` was never committed |
| Listening addresses | Both databases accept connections from this computer only |
| Links and paths in the documents | None broken |

The scripts for the browser, API and random checks are not in the repository.

## What was looked for

| Question | Finding |
| --- | --- |
| Incomplete implementations | None found |
| Broken functionality | Faults 2 to 5, and the escalations page |
| Missing dependencies | None |
| Runtime errors | Fault 1 |
| Incorrect database operations | None found |
| Security issues | Faults 2 to 5 |
| Missing documentation | None found |
| Claims that were not true | "Every unknown word is hidden", see above |

## Remaining limitations

- The new masking and search have not been tried with the real Qwen. Rare words are now hidden, so it may
  understand some replies less well.
- The FAQ search alone finds 8 of 30 newly worded questions. The others go to a person.
- A name that is also an ordinary word, such as "Khushi" or "Lal", can still be sent. Use fictional
  details only.
- A case can be missing from the Human Escalations page for one load, as described above.
- Calls are simulated. This is a prototype, not a production system.

77 of 80 model requests are used, the same as before the audit.
