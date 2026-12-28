# Final submission checklist

28 December 2026. Branch `phase-3`, not pushed anywhere.

## Can the assignment now be submitted as fully complete?

**NO.** One required item is missing: **the two LangSmith traces**. They need the owner's own LangSmith account.
Everything else is ready.

The reviewer also needs a way to reach the repository, because it is only on this computer.

## Each requirement

| Requirement | Status | Where, and what to know |
| --- | --- | --- |
| Repository | COMPLETE WITH LIMITATIONS | Clean and committed. No remote is set up |
| README and setup | COMPLETE | [README](../README.md). Setup was followed on a fresh copy on 28 December |
| Three-minute demo video | COMPLETE WITH LIMITATIONS | [Video](../submission/Shramii_AI_Demo.mp4), 2:58. Real application, computer voice, one saved Qwen answer replayed. [Script](DEMO_VIDEO_SCRIPT.md) |
| LangSmith trace of a successful run | PENDING OWNER ACTION | Prepared and tested without sending. Link: *not created yet* |
| LangSmith trace of a failed run | PENDING OWNER ACTION | Same. Link: *not created yet* |
| Agent flow diagram | COMPLETE | [AGENT_WORKFLOW.md](AGENT_WORKFLOW.md) |
| One-page integration design | COMPLETE | [INTEGRATION_DESIGN.md](INTEGRATION_DESIGN.md), and [one A3 page as PDF](../submission/Integration_Design.pdf). It is a proposal, nothing is connected |
| Results of eight test cases | COMPLETE | [ASSIGNMENT_TEST_RESULTS.md](ASSIGNMENT_TEST_RESULTS.md), 8 of 8 passed |
| Ten JSONL training examples | COMPLETE | [data/training](../data/training/README.md). No model was fine-tuned |
| Ready for the 20-minute review | COMPLETE WITH LIMITATIONS | [INTERVIEW_PREPARATION.md](INTERVIEW_PREPARATION.md). The owner still has to practise |
| Privacy and security | COMPLETE WITH LIMITATIONS | For fictional data only. No sign-in, and masking is not perfect. See [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md) |

## Final validation

| Check | Result |
| --- | --- |
| Ten JSONL lines, each parses and fits the application's form | Passed, `tests/test_training_examples.py` |
| Integration design has APIs, webhooks, tables and failures | Yes. What exists and what is proposed is marked |
| Diagram matches the code | Compared with `graph/workflow.py`, and it renders |
| Eight cases have evidence | Yes, read from the databases during the run |
| Demo script | 2:58, taken from the recording |
| Interview preparation | Compared with the code |
| Links and file names in all documents | 106 links checked, all work |
| Secrets, `.env` in Git | None |
| Sample data | Fictional. The numbers cannot be dialled |
| Traces | Marked as pending. Nothing was sent |
| Backend tests, `ruff`, `mypy` | 933 of 933 passed, no findings |
| Frontend `lint`, `typecheck`, `build` | Passed |
| Demo guide in the real dashboard | 10 of 10 checks passed, with a temporary database |
| Live Qwen | Not tested again. No request was sent |

## Commit

A commit cannot contain its own hash. This command shows the final one:

```powershell
git log -1 --format="%H %s"
```

The package was built on `82d0f67`.

## What the owner has to do

1. **Required: make the two traces.** Follow [LANGSMITH_SETUP.md](LANGSMITH_SETUP.md). Look through both
   traces, share them, and write the links in the table above.
2. **Required: hand over the repository**, for example as a private GitHub repository that the reviewer may open, or as a
   ZIP made with `git archive -o shramii.zip HEAD`. Do not zip the folder itself, because it contains `.env`.
3. **Watch the video.** Replace it with your own recording if you prefer your own voice.
4. **Practise the 20 minutes** with [INTERVIEW_PREPARATION.md](INTERVIEW_PREPARATION.md).
