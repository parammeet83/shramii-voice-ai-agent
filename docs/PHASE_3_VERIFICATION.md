# Phase 3 verification report

28 December 2026. This is an audit of the finished Phase 3. The application was started and used, not
only read. Every result comes from a command that was run on this computer.

**Result:** nine faults were found and fixed. All tests pass on the fixed code. The repository is
ready for the next phase, with the limitations below. During the audit a stand-in inside the application
gave the model's answers, and nothing was sent to Groq. Afterwards ten calls were made with the real
Qwen, and all ten passed. See "Live check with the real Qwen".

## Tests executed

| Test | Result |
| --- | --- |
| Clean copy: install, lock file, `npm ci`, production build | Passed |
| Backend tests | 624 of 624 passed |
| Ruff, mypy, Alembic check | No findings, no missing migration |
| Running API with the stand-in, and the records in both databases | 26 of 26 passed |
| Browser checks with the stand-in | 35 of 35 passed |
| Browser checks with the model off | 77 of 77 passed |
| Qwen's 11 real answers from this morning, given to the fixed code | 18 of 18 assignment and benchmark tests passed |
| `start-all.ps1` with the real settings | Both databases ready, pages open, Qwen shown with 15 requests left |
| Search for the API key in Git history, pages and built files | Not found |

The 26 API checks include a server error, an empty answer, an invalid answer and a timeout from the
model, another Groq plan, invalid input, a foreign host and origin, six calls to one customer at the
same moment, double bookings, and names or phone numbers in the texts for the model.

## Live check with the real Qwen

28 December 2026, 11:25 AM IST, after the fixes. Ten complete calls went through the application's API and
call workflow, on a temporary database with fictional customers. **10 of 10 passed**, with 12 requests and
12,284 tokens (10,450 in, 1,834 out). Every request was answered at the first attempt. Retries were
turned off for this check. Nothing had to be stopped, and no booking changed in any call.

| Call | Fixes | Result | |
| --- | --- | --- | --- |
| Danger and do-not-call, Hinglish | 3 | Safety text, urgent case, number registered. Decided without Qwen | Passed |
| Visit price, Hindi | 1, 2 | ₹299 told in Hindi, visit confirmed | Passed |
| Drain pump price, Hinglish | 1, 2 | ₹1,600 told in Hindi, visit confirmed. This question failed this morning | Passed |
| Urgent, with a relative's name | 6, 7 | Urgent case for a person, name not sent | Passed |
| Unclear reply | 4 | Not taken as a yes. The menu was repeated | Passed |
| Annoyed, but no opt-out | 3 | Qwen reported do-not-call. The fixed rules stopped it, and a person decides | Passed |
| Spoken yes, then details, Hinglish | 4, 5 | Confirmed, with the customer's own words saved | Passed |
| Place and request without punctuation | 9 | Time request goes to a person, only the place was hidden | Passed |
| Name and colony, Hindi | 7, 8 | Name and colony not sent, problem read | Passed |
| Landmark missing | 5 | No landmark invented. The agent asks for it | Passed |

| Request | Call | Purpose | Tokens in + out | Time | Left of our 80 | Left at Groq |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | Visit price, Hindi | Read the reply | 1000 + 180 | 0.83 s | 14 | 47 |
| 2 | Visit price, Hindi | Write the FAQ answer | 371 + 51 | 0.62 s | 13 | 46 |
| 3 | Drain pump price, Hinglish | Read the reply | 990 + 192 | 0.73 s | 12 | 45 |
| 4 | Drain pump price, Hinglish | Write the FAQ answer | 293 + 66 | 0.61 s | 11 | 44 |
| 5 | Urgent, with a relative's name | Read the reply | 987 + 162 | 0.72 s | 10 | 43 |
| 6 | Unclear reply | Read the reply | 964 + 172 | 2.11 s | 9 | 42 |
| 7 | Annoyed, but no opt-out | Read the reply | 964 + 171 | 0.59 s | 8 | 41 |
| 8 | Spoken yes, then details, Hinglish | Read the reply | 967 + 166 | 0.83 s | 7 | 40 |
| 9 | Spoken yes, then details, Hinglish | Read the reply | 977 + 174 | 0.7 s | 6 | 39 |
| 10 | Place and request without punctuation | Read the reply | 979 + 165 | 0.62 s | 5 | 38 |
| 11 | Name and colony, Hindi | Read the reply | 991 + 169 | 0.92 s | 4 | 37 |
| 12 | Landmark missing | Read the reply | 967 + 166 | 0.72 s | 3 | 36 |

The texts sent and the full answers are in `data/evaluation/results/live_fixes.json`.

**What this check does not prove.** Fixes 1, 3, 7, 8 and 9 were clearly used. Qwen made no mistake that would
need fixes 2, 4, 5 and 6: it did not reverse an answer, invent a yes or a detail, or miss the urgency.
Those four are proved only by tests with invented model answers. Each case was run once.

## Faults found and fixed

| | Fault | Effect | Fix |
| --- | --- | --- | --- |
| 1 | The word "चार" (four) was found inside "चार्ज" (charge) | Hindi answers with this word were rejected. 11 of the 20 approved Hindi texts failed their own check | Word limits that know Hindi vowel signs |
| 2 | An answer with the opposite meaning could pass, such as "the visit charge is not payable if you decline" | A wrong promise to a customer | Each part is compared with the approved text for "no" and "not" |
| 3 | Qwen alone could register do-not-call, and with a refusal cancel the visit | Broke the rule that Qwen never decides | The fixed rules must find it too. Otherwise a person decides |
| 4 | Qwen alone could turn an unclear reply into a yes | A visit could be confirmed by mistake | Only a clear yes in the words counts. Otherwise the agent asks again |
| 5 | A problem or landmark that the customer never said was saved, also an unknown marker such as `[PLACE_9]` | Wrong details for the technician | At least half of the words must come from the reply. Otherwise the agent asks |
| 6 | "It is urgent" was lost if Qwen did not report it | An urgent case was treated as normal | The fixed rules can always raise the urgency |
| 7 | Some names were sent: "I am Ramesh", "my husband Rahul", a name in Hindi letters before "बोल रही हूँ", or a name split by an invisible character | Personal details could leave the computer | More patterns. Invisible characters are removed first |
| 8 | "शांति कॉलोनी" was not masked | A place could leave the computer | Same cause as fault 1 |
| 9 | In "near City Mall change it to 4 to 6 pm", the word "change" was hidden with the place | Qwen could not see the request | A place now ends before a request word |

Faults 2 to 6 were found with invented model answers. The saved answers of the real Qwen show none of
them. Only fictional customers were ever used, so no real personal detail was sent.

## Failures during the audit

- The first run of the application checks failed because the stand-in had a wrong setting and did not
  start. Two later runs failed because of errors in the audit scripts. These were not faults of the
  application.
- One existing test was changed. It accepted a problem in other words than the customer's, which fix 5
  no longer allows.

## Correction to the completion report

The report said that Qwen wrote a number in its answer about the drain pump. That was probably wrong.
Fault 1 rejects the approved Hindi text itself for the same reason. Qwen's rejected answer was not
saved, so this cannot be proved. The measured FAQ result of 6 out of 10 is from before the fix. Only
the drain pump question was repeated, and it is now answered.

## Remaining limitations

This list describes commit `b7f91e5`. The FAQ search and the masking of names were improved afterwards, see
the [final stabilization report](PHASE_3_FINAL_STABILIZATION_REPORT.md).

- Fixes 2, 4, 5 and 6 have not yet met a real mistake by Qwen.
- The FAQ search still misses questions that are worded in a new way: search alone finds 6 of 20 unseen
  questions. They go to a person.
- No pattern can recognise every name, such as one in small letters. Use fictional details only.
- The checks are strict. If Qwen rewords a problem instead of copying it, the agent asks again.
- At most 80 requests in 24 hours, and Qwen on Groq is a preview model.
- Calls are simulated. The browser sends recorded speech to Google or Microsoft.

## Ready for the next phase?

**Yes.** No known critical fault is open.
