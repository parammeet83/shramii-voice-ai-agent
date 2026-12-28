# Final submission checklist

28 December 2026. Branch `phase-3`, published in the private repository
<https://github.com/parammeet83/shramii-voice-ai-agent>.

## Can the assignment now be submitted as fully complete?

**YES.** Every required item exists, some with the limitations listed below. One step is left for the owner: the reviewer
has no access yet, because the repository is private and an invitation has not been sent.

## Each requirement

| Requirement | Status | Where, and what to know |
| --- | --- | --- |
| Repository | COMPLETE WITH LIMITATIONS | [parammeet83/shramii-voice-ai-agent](https://github.com/parammeet83/shramii-voice-ai-agent), private, branch `phase-3`. Commit `5c914a9c98d0c8024697e39d67def44589e31813` was compared with GitHub: all commits and files matched. The reviewer has not been invited yet |
| README and setup | COMPLETE | [README](../README.md). Setup was followed on a fresh copy on 28 December |
| Three-minute demo video | COMPLETE WITH LIMITATIONS | [Video](../submission/Shramii_AI_Demo.mp4), 2:58. Real application, computer voice, one saved Qwen answer replayed. [Script](DEMO_VIDEO_SCRIPT.md) |
| LangSmith trace of a successful run | COMPLETE | [Successful call: visit confirmed](https://aws.smith.langchain.com/public/4f11bc66-3d9f-4eaf-a732-0b4c600a1828/r/fb9c8eef-0310-4f50-a322-b4ee15f1e20b?start_time=2026-12-28T14%3A19%3A19.626659Z) |
| LangSmith trace of a failed run | COMPLETE | [Failed call: no definite time, handed to a person](https://aws.smith.langchain.com/public/fb717fda-a706-4a30-bd06-49159049eb56/r/9e68d421-4732-4108-ab4b-06901c20e04e?start_time=2026-12-28T14%3A19%3A19.70778Z) |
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
| Links and file names in all documents | 105 internal links checked, all work |
| Secrets, `.env` in Git | None |
| Sample data | Fictional. The numbers cannot be dialled |
| Traces | Uploaded and publicly shared. Both links were opened on 28 December and show the expected result. Ids and reasons are hidden in the overview of each |
| Backend tests, `ruff`, `mypy` | 942 of 942 passed, no findings |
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

1. **Required: give the reviewer access.** Invite them under
   [Settings, Collaborators](https://github.com/parammeet83/shramii-voice-ai-agent/settings/access), or send a ZIP made with `git archive -o shramii.zip HEAD`. Do not zip the folder itself, because it contains `.env`.
2. **Check how long the trace links stay available.** LangSmith deletes traces after a retention period that depends on the
   account. Look it up there, and keep a screenshot of both traces.
3. **Watch the video.** Replace it with your own recording if you prefer your own voice.
4. **Practise the 20 minutes** with [INTERVIEW_PREPARATION.md](INTERVIEW_PREPARATION.md).
