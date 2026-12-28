# LangSmith traces

**Both traces are pending. They need the owner's LangSmith account.** `.env` holds only a three-digit placeholder as
key, and tracing is off. No trace was sent, so there is no trace id or link.

What is ready is one command that makes both traces without personal data. It was tested on this computer only.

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
method. Create an API key under **Settings**. Never put it in chat or in Git.

**2. Write it in `.env`:**

```
LANGSMITH_TRACING=true
LANGSMITH_API_KEY=your key
LANGSMITH_PROJECT=shramii-ai
```

Only for an account in the EU region, also run this in the PowerShell window:

```powershell
$env:LANGSMITH_ENDPOINT = "https://eu.api.smith.langchain.com"
```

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

The command repeats the check and stops if it finds a personal detail. Then it sends the traces, reads them back from
LangSmith, checks them again, and prints their addresses.

**5. Share them.** Open each address, look through the steps yourself, then choose **Share** in the menu at the top of the details. Anyone with that link can
read the trace. **Settings > Shared URLs** lists the links and can end the sharing. Put both links in [FINAL_SUBMISSION_CHECKLIST.md](FINAL_SUBMISSION_CHECKLIST.md).

**6. Switch tracing off:** set `LANGSMITH_TRACING=false`.

## What was tested

- `make_traces` sent both traces to a stand-in on this computer. Everything it received, about 180,000 characters,
  was searched for all names, phone numbers, addresses, landmarks, ids and sentences of the two calls. None was found.
  The list of all distinct values was also read by eye.
- `backend/tests/test_tracing.py` checks the mask with the state of a real simulated call.
- **Not tested:** `--send` with a real account.
