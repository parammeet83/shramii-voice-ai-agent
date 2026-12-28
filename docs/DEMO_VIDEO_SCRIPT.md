# Demo video

**[submission/Shramii_AI_Demo.mp4](../submission/Shramii_AI_Demo.mp4)** is the final version: 3 minutes 16.53 seconds,
1920 by 1080, with narration and captions. The owner recorded the narration in their own voice, and has reviewed and approved the
video.

## How it was made

- It shows the **real application**: the production dashboard, the API, LangGraph and both databases, with fresh demo data
  in a separate database. A script moved the mouse and typed. Nothing on the pages was drawn afterwards.
- **The Qwen answer in Ananya's call is a replay.** It is the answer that the real model gave to the same sentence on
  28 December, saved in `data/evaluation/results/live_fixes.json`. No live request was made. The video says so. The
  dashboard's line about AI requests left counts these replays.
- The database pages show the unchanged output of `psql` and Python, run during the recording. The MongoDB document is
  shortened.
- The first picture is the diagram from [ARCHITECTURE.md](ARCHITECTURE.md).
- **The voice is the owner's own.** It has a personal introduction and all 13 narration sections below. No generated voice is
  used. Repeated readings and long silences were cut, and the loudness was evened out. The speaking speed is unchanged.
- The speed of the screen recording was adjusted to the voice. Scene 4 runs about a third slower than it was recorded.
- An earlier version with a computer voice is kept on the owner's computer as a backup. It is not part of the submission.

## Script

| Time | On screen | Narration |
| --- | --- | --- |
| 0:00 | Architecture diagram | Good morning. I am Parammeet, currently pursuing my B.Tech in Computer Science and Engineering from BIT Mesra. |
| 0:07 | Architecture diagram | Shramii AI confirms tomorrow's appliance repair visits. Three agents, connected in LangGraph, call the customer, collect the details, and decide the next step. Calls are simulated, and every customer is fictional. |
| 0:25 | Overview, then Technician Schedule | This is the dashboard. Ten visits are booked for tomorrow, for three technicians, and four customers are on the waiting list. The schedule shows who goes where. Both morning slots are full. |
| 0:44 | Call Ananya Deshpande, key 1 | I call Ananya. The calling agent plays the menu, and she presses one to confirm. The detail agent then asks for the problem and a landmark. |
| 0:58 | Hindi reply with a price question | She answers in Hindi: her fridge is not cooling, she lives near City Mall, and how much is the visit? This recording replays a saved answer of the Qwen model, so no live request is made. |
| 1:21 | Answer with ₹299, details, confirmed | The price comes from an approved sample list. The reply became structured details, and the visit is confirmed. |
| 1:33 | Harpreet Singh, key 2, then the schedule with Vikram Chavan | Harpreet presses two to cancel. The decision agent frees the slot, and gives it to a suitable customer from the waiting list. |
| 1:45 | Rohit Sharma, key 1, burning smell | Rohit reports a burning smell. Fixed rules take over, without any model: safe advice, no ordinary scheduling, and an urgent case for a person. |
| 2:00 | Meera Iyer, "Do not call me again" | Meera asks us not to call again. Her number is blocked at once, and her call button is gone. |
| 2:10 | Human Escalations | A person sees each case, with the customer's own words and a recommended action. Rohit's burning smell is marked as an electrical danger. |
| 2:23 | Propose another time, 4–6 pm, already agreed | The executive has phoned Rohit and agreed on a later time. One decision settles the case, and moves the visit in one transaction. |
| 2:37 | Agent Activity | Agent activity shows every decision, with a one line reason. |
| 2:45 | SQL query, then the table `technician_schedules` | In PostgreSQL, this query lists tomorrow's schedule by technician. A constraint refuses to book the same technician twice. |
| 2:59 | One MongoDB document and one query | MongoDB keeps the conversations, the extracted details and the decisions. The last query finds the cases sent to a person. That was Shramii AI. Thank you. |

## To record the screen again

Press **Windows + Alt + R** in Chrome, which starts and stops the recorder of
Windows.

1. In `.env`, set `LLM_PROVIDER=` (empty). Close the backend window, then run:

   ```powershell
   .\scripts\start-all.ps1 -ResetDemo
   ```

   `-ResetDemo` deletes your earlier demo calls.
2. Open <http://localhost:3000> in Chrome, full screen. Close other tabs, and switch notifications off.
3. Record the scenes in the order above, with these sentences:
   - Ananya, key 1: `मेरे फ्रिज में कूलिंग नहीं हो रही है। सिटी मॉल के पास। समय ठीक है।` Without the model there is no price
     answer. For that, keep Qwen on. It needs one or two live requests.
   - Harpreet, key 2
   - Rohit, key 1: `There is a burning smell from the machine`
   - Meera, no key: `Do not call me again`
   - Escalations, Rohit: **Propose another time**, Evening, any name and reason, tick "I already spoke with the
     customer", **Save and settle the case**
4. For the databases, show the two queries in [DATABASE_SCHEMA.md](DATABASE_SCHEMA.md).
5. Check that no key, `.env` file or private window is visible. Save the recording under a new name, so that the
   approved video is not overwritten.
