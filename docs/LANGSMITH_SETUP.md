# LangSmith traces

**Both traces were uploaded on 28 December 2026 and are publicly shared:**

- [Successful call: visit confirmed](https://aws.smith.langchain.com/public/4f11bc66-3d9f-4eaf-a732-0b4c600a1828/r/fb9c8eef-0310-4f50-a322-b4ee15f1e20b?start_time=2026-12-28T14%3A19%3A19.626659Z)
- [Failed call: no definite time, handed to a person](https://aws.smith.langchain.com/public/fb717fda-a706-4a30-bd06-49159049eb56/r/9e68d421-4732-4108-ab4b-06901c20e04e?start_time=2026-12-28T14%3A19%3A19.70778Z)

LangSmith keeps traces only for a limited time, which depends on the account. Check the retention there, and keep a
screenshot of both. If a link stops working, one command makes new traces, as described below.

## What is sent

A LangSmith trace normally holds the whole state of a call: name, phone number and conversation. The masking for Qwen
does not cover that. `backend/app/agents/tracing.py` now keeps only values that are known to be harmless, such as
numbers, yes or no, and fixed words like `confirm`. **Everything else becomes `[hidden]` before it leaves this
computer.** The whole application uses this masked client.

| Visible in the trace | Hidden |
| --- | --- |
| The steps of the graph and their order, errors by type | Names, phone numbers, addresses, landmarks |
| Choice, decision, reason code, appliance, time slot | The conversation, the problem, reasons in words |
| Which details were found or missing, confidence | Ids of customers, visits and technicians |

Also visible: the time of each step, software versions and the version of Windows.

| Trace | What happens |
| --- | --- |
| Successful call: visit confirmed | Key 1, then all details. All three agents run. `CONFIRM_VISIT` |
| Failed call: no definite time, handed to a person | Key 3, then "Come sometime after lunch, maybe". `HUMAN_HANDOFF`, category `unclear_response`, `booking_changed: false` |

The second call fails in a controlled way: the request cannot be completed, nothing is guessed, and a person gets it.
Pauses appear in LangSmith as `GraphInterrupt`. That is how LangGraph waits for a customer, not a fault.

The calls use a temporary database and the keyword reader, so no Groq request is made and the traces show no model call.

## Steps for the owner

**1. Create the key.** Sign up at <https://smith.langchain.com> on the free Developer plan, without a payment
method. Create an API key under **Settings**. A Tracing Only key is enough to upload. Never put it in chat or in Git.

**2. Write it in `.env`:**

```
LANGSMITH_TRACING=true
LANGSMITH_API_KEY=your key
LANGSMITH_PROJECT=shramii-ai
LANGSMITH_ENDPOINT=https://api.smith.langchain.com
```

The endpoint must match the region of the account. If LangSmith opens at `eu.smith.langchain.com`, use
`https://eu.api.smith.langchain.com`. If it opens at `aws.smith.langchain.com`, use `https://aws.api.smith.langchain.com`, as for
the two traces above. A variable set in the PowerShell window wins over `.env`.

**3. Check first. This sends nothing:**

```powershell
cd backend
uv run python -m scripts.make_traces
```

It must end with `PASS` and "Nothing was sent to LangSmith".

**4. Send both traces:**

```powershell
uv run python -m scripts.make_traces --send
```

The command repeats the check and stops if it finds a personal detail. Then it reports two things separately:

| Message | Meaning |
| --- | --- |
| `PASS  LangSmith accepted both traces` | The upload worked |
| `FAIL  Not uploaded: HTTP 403` | The upload was refused. Check the region first, then the key and its workspace |
| `PASS` with an address | The trace was read back and checked again |
| `SKIP  … this key may not read it` | Normal for a Tracing Only key. Open the project in LangSmith and check the trace yourself |

**5. Share them.** Open each trace, look through the steps yourself, then choose **Share** in the menu at the top of the details. Anyone with that link can
read the trace. **Settings > Shared URLs** lists the links and can end the sharing. Put both links in [FINAL_SUBMISSION_CHECKLIST.md](FINAL_SUBMISSION_CHECKLIST.md).

**6. Switch tracing off:** set `LANGSMITH_TRACING=false`.

## What was tested

- `make_traces` sent both traces to a stand-in on this computer. Everything it received, about 180,000 characters,
  was searched for all names, phone numbers, addresses, landmarks, ids and sentences of the two calls. None was found.
  The list of all distinct values was also read by eye.
- `backend/tests/test_tracing.py` checks the mask with the state of a real simulated call.
- The upload, a refused upload and a refused read-back were tested with a stand-in on this computer.
- The owner's real upload worked with the endpoint of the AWS region. An earlier attempt with the default US endpoint was
  refused with HTTP 403.
- Both public links were opened. They show `CONFIRM_VISIT` for the first call, and `HUMAN_HANDOFF` with an unchanged booking
  for the second. Ids and reasons are hidden in the overview. Not every single step was opened by hand.
