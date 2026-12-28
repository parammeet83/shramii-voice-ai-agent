# Phase 3 final stabilization report

28 December 2026. Every result comes from a command that was run on this computer.

**Classification: PASS WITH LIMITATIONS.** All critical tests pass, and no safety, do-not-call or booking
rule changed. Privacy is much stronger and stops the request when in doubt. The FAQ search gives fewer
wrong matches, but it still misses most questions that are worded in a new way.

**No request was sent to Groq during this work.** The new code has therefore not been tried with the real
Qwen.

**Later audit:** some of the results below describe commit `b73015c`. The
[final verification](PHASE_3_FINAL_VERIFICATION.md) found six more faults in the masking, which are fixed.

## 1. Baseline

Branch `phase-3`, commit `b7f91e5`, clean working tree, all earlier safety and do-not-call fixes present.
624 of 624 backend tests passed before any change.

## 2. Faults found and fixes

**FAQ search**

| Fault | Fix |
| --- | --- |
| Hindi and Hinglish spellings did not match ("पम्प" and "पंप", "saaf" and "saf") | Common spellings are made equal. One wrong letter in a long word is corrected if only one known word is near |
| Ordinary verbs lowered the score, so correct questions fell below 0.45 | A list of verb forms and small words that do not count |
| Fixed phrases missed "gas" and "fill" with words between them | Three pairs of words: gas, drum cleaning and AC service |
| Wrong matches, such as "Do you charge more for a visit on a holiday?" | A question with an unknown word is not answered |
| If Qwen translated a question wrongly, the English version alone could find a price | The customer's words and the English version must fit the same entry |

The method (TF-IDF with three-letter pieces), the minimum score of 0.45 and the limit of three entries
did not change. Prices and FAQ texts did not change. Only the word list for the search grew.

**Privacy**

| Fault | Fix |
| --- | --- |
| Names in small letters were sent: "i am ramesh", "my husband rahul", "मेरे पति राहुल" | A local list of common names, and phrases that announce a person |
| Rare names and places were sent | **Every word that is not known to be ordinary is hidden.** The real word is put back on this computer |
| More invisible characters could split a name | All are removed first. Letters from other alphabets stop the request |
| Spelled names, mixed digits and words, vehicle and bank codes, some web addresses | New patterns |
| A CVV or password was sent | It is hidden, or the request is stopped |
| The last check did not look for names | It now repeats the search for names and unknown words on the exact text |

**Model answers**

| Fault | Fix |
| --- | --- |
| A question that Qwen missed was lost | The fixed rules add it, so it is answered or goes to a person |
| Qwen could name another appliance than the customer | The customer's words decide |
| An invented address or request was saved | The case still goes to a person, with the customer's own words |

## 3. FAQ results before and after

Search alone, with only the customer's words. Precision is the share of matches that are right.

| Questions | Recall before | Recall after | Precision before | Precision after | Wrong matches | Unknown questions passed on |
| --- | --- | --- | --- | --- | --- | --- |
| **Final 60, fresh** | **0.20 (6 of 30)** | **0.27 (8 of 30)** | **0.67** | **0.80** | **3 to 2** | **27 to 28 of 30** |
| Tuning 60 | 0.17 | 0.93 | 0.71 | 1.00 | 2 to 0 | 28 to 30 of 30 |
| Tuning 40 | 0.40 | 1.00 | 0.73 | 1.00 | 3 to 0 | 17 to 20 of 20 |
| Second tuning 60 | 0.20 | 0.63 | 0.60 | 1.00 | 4 to 0 | 26 to 30 of 30 |
| Earlier 40 ("6 of 20") | 0.30 | 1.00 | 0.86 | 1.00 | 1 to 0 | 19 to 20 of 20 |
| First 40 | 0.85 | 1.00 | 1.00 | 1.00 | 0 | 20 of 20 |
| Second visit | 0.60 | 1.00 | 1.00 | 1.00 | 0 | 5 of 5 |

**Only the first row is a fair result.** The search was improved with the other questions, so their high
numbers show that the fixes work, not how well new questions are found. The final 60 were written after
the search was finished and were used once. The same author wrote the questions and the word list.

Two earlier rounds were measured with fresh questions as well: recall 0.17 to 0.40 on the first 60, and
0.20 to 0.17 on the second 60. Wrong matches fell to 0 in both.

The two remaining wrong matches are "Has my payment gone through?" (payment) and "agar main ghar par na
mila to fine lagega kya" (adult at home). Neither is a price. Qwen must still say that the text fully
answers the question, or a person gets it.

In a call the search also gets Qwen's English version of the question. With the 20 English versions saved
from the real run this morning, 10 of 10 known questions are found (before: 7), and 10 of 10 unknown ones
are passed on. These questions were also used for tuning.

## 4. Privacy results

All people and places are invented. "Leaked" means that at least one personal detail stayed readable.

| Sentences | Leaked before | Leaked after | Request stopped after |
| --- | --- | --- | --- |
| **Last 35, fresh when measured** | **24** | **1, then fixed** | 0 |
| First 84 | 59 | 0 | 3 |
| Next 59 | 30 | 1 | 1 |
| Next 41 | 26 | 0 | 3 |

- The one sentence that still leaks is "lal bahadur school ke saamne". The word "lal" stays, because it
  also means "red".
- Of the last 20 fresh ordinary replies, 16 stayed unchanged. In 4, one or two rare words were hidden.
- 42 of the 43 texts that the real Qwen received earlier are sent exactly as before. In the other one, two
  parts of one place are now hidden as one.

## 5. Safety and do-not-call

101 tests on danger, safety texts and do-not-call pass. In the browser, 5 of 5 safety checks and 5 of 5
do-not-call checks pass, with the stand-in and with the model off. The approved safety texts and the
files that decide about danger and do-not-call were not changed.

## 6. Tests and results

| | Test | Command | Result |
| --- | --- | --- | --- |
| 1 | Backend suite | `python -m pytest` | 874 of 874 passed |
| 2 | Ruff | `ruff check .` and `ruff format --check .` | No findings |
| 3 | Mypy | `mypy` | No findings in 68 files |
| 4 | Migrations | `alembic check` | Nothing missing |
| 5 | Frontend lint | `npm run lint` | Passed |
| 6 | Frontend types | `npm run typecheck` | Passed |
| 7 | Production build | `npm run build` | Passed |
| 8 | API and database records | Audit script, stand-in | 26 of 26 passed |
| 9 | Browser | Playwright scripts, stand-in | 45 of 45 passed |
| 10 | Browser | Playwright scripts, model off | 77 of 77 passed |
| 11 | FAQ evaluation | `python -m scripts.evaluate_faq` | See section 3 |
| 12 | Privacy | `pytest tests/test_privacy.py` | 282 passed |
| 13 | Safety and do-not-call | `pytest -k "danger or do_not_call or …"` | 101 passed |
| 14 | Simultaneous and double bookings | `pytest -k "double or simultaneous or …"`, `python -m scripts.verify postgres` | 7 passed, PostgreSQL refused the second booking |
| 15 | Timeout, invalid, empty, used-up budget | `pytest -k "failure or invalid or budget or …"` | 36 passed |

Groups 12 to 15 are also part of the 874.

- **Fixed rules only, no model:** 1 to 7, 10, 11, 12, 14 and most of 13.
- **Stand-in for the model:** 8, 9, 15 and parts of 1 and 13.
- **Real Qwen:** none in this work. The 10 live calls in
  [PHASE_3_VERIFICATION.md](PHASE_3_VERIFICATION.md) were made before these changes.
- **Replay, not a live test:** 11 answers that Qwen gave this morning were given to the new code. The 18
  assignment and benchmark tests pass.

The scripts for 8 to 10 are not in the repository.

**Failures on the way:** the first version of the new check hid the word "OTP" before it could stop the
request, so an OTP or CVV would have been sent. The tests found this, and it was fixed. One existing test
was changed, because its example question is now found without the English version.

## 7. Files changed

- Search: `backend/app/rag/knowledge.py`, `data/knowledge/terms.json`
- Privacy: `backend/app/agents/privacy.py`, `backend/app/agents/names.py` (new)
- Model answers: `backend/app/agents/reader.py`, `backend/app/agents/safeguards.py`
- Tests: `test_faq.py`, `test_privacy.py`, `test_model.py`, `privacy_sentences.json` (new)
- Evaluation: `backend/scripts/evaluate_faq.py` (new), four question files and four result files in
  `data/evaluation`
- Documents: this report, `AGENTS.md`, `PHASE_3_VERIFICATION.md`, `README.md`

Not changed: frontend, database schemas, booking rules, safety texts, prices, FAQ texts, model settings
and request budget.

## 8. Remaining limitations

- About 7 of 10 newly worded questions are not found by the search alone. They go to a person.
- No check can recognise every name. A name that is also an ordinary word can still be sent. Use
  fictional details only.
- Qwen sees a marker instead of a rare word, so it may understand some replies less well. This has not
  been measured with the real Qwen.
- "ek visit mein do machine ka charge kitna hai" finds the visit charge. The search does not notice that
  two machines are meant.
- Calls are simulated. This is a prototype, not a production system.

## 9. Zero spend

`model.py`, `budget.py` and the settings did not change: Groq's free plan only, the same Qwen model, 80
requests in 24 hours, 5 in a minute, no other provider and no paid fallback. The counter showed 77 of 80
before and after this work.

## 10. Commit

`fix: stabilize phase 3 rag and privacy validation`, the commit after `b7f91e5` on branch `phase-3`. A
commit cannot contain its own hash. `git log -1 --format=%h -- docs/PHASE_3_FINAL_STABILIZATION_REPORT.md`
shows it. Nothing was pushed.
