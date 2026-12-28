# Demo guide

Nine scenarios with fictional customers, in about ten minutes. The sentences below are tested: one automatic
test plays all of them in this order (`backend/tests/test_demo_guide.py`).

**Say only fictional details.** Prices, policies, customers and phone numbers in this project are invented.

## Before the demo

**1. Choose how replies are read.**

| | Without the model (recommended) | With Qwen |
| --- | --- | --- |
| Setting in `.env` | `LLM_PROVIDER=` (empty) | `LLM_PROVIDER=groq`, with a key |
| Requests to Groq | None | One or two for most typed or spoken replies. Have at least 20 of the 80 left |
| Result | The same every time, as described here | The wording can differ. Not tried with these exact sentences |

With Qwen and a used-up budget, a typed reply goes to a person, so scenarios 1 and 4 would not be
confirmed. The AI Calling page shows which mode is active and, with Qwen, how many requests are left.

**2. Restart with fresh demo data.** Close the backend window first, because `.env` is read only at the start.
`-ResetDemo` deletes the calls and cases of the demo customers and puts their visits on the new tomorrow.

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\scripts\start-all.ps1 -ResetDemo
```

**3. Open** <http://localhost:3000> in Chrome or Edge. The overview shows 10 visits, 10 not answered
yet, and 0 for confirmed, cancelled, need a person, urgent and do not call.

Calls are on **AI Calling**. Press **Call** beside the customer, then the key, then type the reply and press
**Send**. Answering aloud works too, but the browser may hear other words.

## Scenarios

### 1. Confirmed appointment

Ananya Deshpande, key **1**:

> The fridge is not cooling. The landmark is City Mall. The booked time is fine.

**Expected:** "Visit confirmed". The panel lists the problem and the landmark. Her status is Confirmed.

### 2. Rescheduling request

Harpreet Singh, key **1**:

> It does not spin. The landmark is the bus depot. Change it to 4 to 6 pm.

**Expected:** "Human review needed". The visit **stays at 2–4 pm**, because only the executive may agree to
a time the agent did not offer.

### 3. Ambiguous response

Nikhil Bhosale, key **3**, then one reply after each question:

> Come sometime after lunch, maybe

> Not heating

> near the school

**Expected:** the agent does not trust the unclear reply, asks for the details one by one, and then hands over.
"Human review needed", and the visit stays at 4–6 pm. Nothing is confirmed.

### 4. Hindi and Hinglish

Kavita Joshi, key **1**:

> माइक्रोवेव गरम नहीं हो रहा है। सिटी मॉल के पास। समय ठीक है।

Imran Qureshi, key **1**:

> AC thanda nahi kar raha hai. City Mall ke paas. Time theek hai.

**Expected:** the agent speaks Hindi with both, and both visits are confirmed.

### 5. Electrical and gas danger

Rohit Sharma, key **1**:

> There is a burning smell from the machine

Thomas Mathew, key **1**:

> I smell gas near the machine

**Expected:** the agent gives fixed safety advice and never tells the customer to unplug the appliance. **Human
Escalations** shows both cases as Urgent, one with "ELECTRICAL DANGER" and one with "GAS DANGER".

### 6. Do not call

Meera Iyer, **without a key**, type:

> Do not call me again

**Expected:** the number is on the do-not-call list. A red "DO NOT CALL" replaces her Call button, and the
backend refuses a new call too. Her visit was not settled, so a case is open for the executive.

### 7. Executive review

1. On **Human Escalations**, find Harpreet Singh. Choose **Accept request**, enter a name and a reason, and
   press **Save and call the customer**.
   **Expected:** "Saved. The agent is calling Harpreet Singh. The appointment stays until they accept."
2. On **AI Calling**, his visit is still at 2–4 pm. Press the button to answer the call back, then **1**.
   **Expected:** "Visit moved", and the time is now 4–6 pm. The free 2–4 pm place goes to Vikram
   Chavan from the waiting list.

### 8. Two executives at once

1. Open **Human Escalations** in two browser windows.
2. In both, go to Nikhil Bhosale, choose **Reject request**, enter a name and a reason, and tick "I already spoke
   with the customer and they agreed".
3. Press **Save and settle the case** in the first window, then in the second.

**Expected:** the first says "Saved. The case of Nikhil Bhosale is settled." The second says "Not saved for
Nikhil Bhosale. This case is already resolved". One decision is stored.

### 9. The data stays

1. Open **Overview** and press F5.
2. For a stronger proof, close the backend window, run `.\scripts\start-all.ps1` **without** `-ResetDemo`, and
   reload.

**Expected** both times:

| Visits tomorrow | Confirmed | Not answered yet | Cancelled | Need a person | Urgent | Do not call | Waiting list |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 11 | 5 | 3 | 0 | 3 | 2 | 1 | 3 |

**Conversations** has eight calls, and **Human Escalations** has two settled cases.

## If something goes wrong

| Problem | What to do |
| --- | --- |
| "localhost refused to connect" | Run `.\scripts\start-all.ps1`, and keep both new windows open |
| A customer has no Call button | They were called already. Start again with `-ResetDemo` |
| "The reply was not read" | Qwen failed or the budget is used up. Use the mode without the model |
| The microphone does not work | Type the reply. The result is the same |

## Check the demo without the dashboard

```powershell
cd backend
uv run python -m pytest tests/test_demo_guide.py
```

It uses a separate test database.
