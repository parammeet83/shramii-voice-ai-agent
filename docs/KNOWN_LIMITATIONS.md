# Known limitations

Shramii AI is a working prototype for an assignment. It is not ready for production.

## Not finished

| Part of the assignment | State |
| --- | --- |
| Integration design | Not written. The Integration Design page lists only the four planned parts |
| Ten fine-tuning samples in JSONL | Not written. `data/training` has only a note |
| LangSmith traces | The code supports tracing, but no key is set up and no trace was made |
| Demo video | Not recorded. [DEMO_GUIDE.md](DEMO_GUIDE.md) can be used as the script |

The Phase 5 instructions did not ask for the first two, and did not allow new features.

## Calls and voice

- Calls are simulated in the browser. There is no telephone line.
- Speech recognition is the browser's own. Google or Microsoft receives the recorded speech **before** this
  application can hide anything, so only fictional details may be spoken.
- Speech recognition was tested with a stand-in, not with many real speakers.

## Language model

- The free plan and the application's own limit of 80 requests in 24 hours are enough for a demo, not for daily
  work.
- If the model fails or the budget is used up, a typed or spoken reply goes to a person. Menu keys, danger and
  do-not-call still work. The keyword reader is used only when no model is configured.
- The keyword reader knows common words only. It asks again, or hands over, when it does not understand. It
  can put extra words into the landmark if a reply has no punctuation.
- The privacy masking and the search were changed after the last full test with the real Qwen. Since then
  they were tested with stand-ins and saved answers.
- No masking finds every name. That is why real customer data must not be used.

## Prices and policies

- The eight prices and twelve FAQ entries are fictional.
- The search compares words and spellings, not meaning. Of 30 newly worded questions it answered 8, and passed
  the others to a person. Two of 30 unknown questions got an entry that does not fit. See the
  [test report](TEST_REPORT.md#how-well-the-search-answers-questions).

## Dashboard

- There is no sign-in, and the executive's name is typed freely. The application must stay on this computer.
- A page does not update by itself when a colleague changes something. Reload it.
- The frontend has no automatic tests in the repository. It was tested with browser scripts that are
  not part of the repository.
- One click on the call page timed out in a single test run of Phase 4. It did not happen again, and the cause is
  unknown.

## Operation

- One region, one time zone and four fixed time slots a day.
- Demo visits are for one day. On a new day, use `-ResetDemo`.
- There are no backups, no monitoring and no load tests.
- The start scripts are for Windows. Docker Compose is provided for the databases, but was not tested here,
  because Docker is not installed on this computer.
