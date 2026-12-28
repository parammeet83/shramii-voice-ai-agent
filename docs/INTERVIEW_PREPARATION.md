# Interview preparation

Everything here describes what the code does today. Read the file named in each row before the interview.

## A 20-minute explanation

| Minutes | Topic | Main point | Where |
| --- | --- | --- | --- |
| 0–1 | Problem | Ten visits tomorrow, three technicians, four people waiting. Confirm by phone, then update the schedule | `docs/DEMO_GUIDE.md` |
| 1–3 | Architecture | Next.js calls FastAPI. FastAPI runs LangGraph. PostgreSQL holds facts, MongoDB holds records | `docs/ARCHITECTURE.md` |
| 3–4 | Calling agent | Checks the do-not-call registry first, plays the menu, reads the key. A wrong key repeats the menu, three go to a person | `agents/calling.py` |
| 4–6 | Detail agent | Turns a reply into checked JSON, asks only for what is missing, answers questions | `agents/detail.py`, `schemas/extraction.py` |
| 6–7 | Decision agent | Fixed rules in a fixed order. It confirms, cancels, moves, or hands over, and logs one line of reason | `agents/policy.py`, `agents/decision.py` |
| 7–9 | LangGraph | One typed state, conditional edges, and pauses where the graph waits for a person | `docs/AGENT_WORKFLOW.md`, `graph/` |
| 9–10 | LangChain | Connection to Qwen, messages, and output as a Pydantic form. Nothing else | `agents/model.py`, `agents/reader.py` |
| 10–11 | RAG | Local search in 12 FAQ entries and 8 prices. No clear match means no answer | `rag/` |
| 11–12 | Two databases | Linked facts with rules, against nested records of changing shape | `docs/DATABASE_SCHEMA.md` |
| 12–14 | Scheduling | One transaction, one lock, and a constraint that refuses overlaps | `services/scheduling.py` |
| 14–15 | Human handoff | The booking stays. An executive decides, the customer accepts, then it changes | `docs/EXECUTIVE_REVIEW.md` |
| 15–16 | Safety and do-not-call | Found by fixed rules before the model is asked | `agents/policy.py` |
| 16–17 | Privacy | Masked before Qwen and LangSmith. Masking is not perfect, so only fictional customers | `agents/privacy.py`, `agents/tracing.py` |
| 17–18 | Tests | Eight assignment cases, real databases, saved results of the real model | `docs/ASSIGNMENT_TEST_RESULTS.md` |
| 18–20 | Limits and next steps | No telephone, no sign-in, no fine-tuning. Then questions | `docs/KNOWN_LIMITATIONS.md` |

Paths without `docs/` are in `backend/app/`.

**Show one thing live:** call Ananya, press 1, and answer "Not cooling, near City Mall, the time is fine". Then show
the JSON, the decision, and the schedule. Decide before whether Qwen is on, because it uses the request budget.

## Likely questions

**1. Why LangGraph instead of a simple chain?**
A chain runs forward once. This call goes back to ask again, branches by answer, and stops for hours until an
executive decides. LangGraph gives conditional edges, loops, and pauses that are saved in PostgreSQL and survive a
restart.

**2. What does LangChain do, then?**
It connects to Qwen on Groq (`ChatGroq`), builds the messages, and returns the output as a Pydantic object. LangGraph
decides what happens next.

**3. Why both PostgreSQL and MongoDB?**
A booking links a visit, a customer and a technician, and must be correct, so it needs transactions and constraints. A
transcript is one nested document of any length, and the extracted JSON changes. A `call_session_id` links the two.

**4. How is double booking prevented?**
Twice. Schedule changes take one advisory lock, so they happen one after the other. In addition, the exclusion constraint
`ex_technician_schedules_no_overlap` refuses two booked rows with the same technician and overlapping times, even if the
code has a bug. A test sends eight requests for one slot at once.

**5. Why not a unique constraint on technician and start time?**
It would accept 10 to 12 beside 9 to 11, because the start times differ. The exclusion constraint compares time ranges.

**6. How are ambiguous responses handled?**
Missing details are asked for again. "Sometime after lunch, maybe" is marked as vague. No slot is guessed, the booking
stays, and a person gets the case.

**7. What if the customer presses 1 and then says they will not be home?**
The latest clear statement wins. It becomes a request for another time, and nothing is confirmed.

**8. What happens if the model times out?**
After ten seconds the application asks once more, if the request budget allows it. If that fails too,
the booking stays, and a person gets the customer's own words with the reason. Menu keys, danger and do-not-call still work,
because they need no model.

**9. How does RAG prevent invented prices?**
The answer must come from an approved entry. Qwen sees `[PRICE_1]` instead of the number, and the code fills in the
amount. An answer with any other number or promise is rejected. Without a clear match, the question goes to a person.

**10. Is it real RAG without a vector database?**
It retrieves entries, gives them to the model, and generates an answer from them. The search uses TF-IDF on words and
three-letter pieces, which is enough for 20 entries and runs locally. Its weakness is meaning: of 30 newly worded questions
it answered 8 and passed on the rest. Embeddings are the next step.

**11. How is the JSON validated?**
By the Pydantic form `ReplyReading`. An invalid answer is asked for once more. Then fixed checks compare times, dates and
cancellations with the customer's own words.

**12. Why does the model not decide about bookings?**
A wrong booking or a missed danger costs more than a stiff sentence. Fixed rules can be tested and explained. The model
only reads and words text.

**13. Why is human review required?**
The company may not be able to offer what the customer wants. The executive decides, the agent calls back, and the visit
changes only if the customer accepts.

**14. How are safety cases handled?**
Fixed rules find words such as burning smell, smoke, sparks or shock in English, Hindi and Hinglish. The customer hears
fixed advice, never to unplug the appliance. An urgent case opens and ordinary scheduling stops.

**15. What happens after "Do not call me again"?**
The number goes into the registry at once. Every new call checks it first and is refused. If danger was mentioned too, the
urgent case says DO NOT PHONE.

**16. How is customer data protected?**
Names, phone numbers, addresses and places are masked before Qwen, and put back on this computer. If something may
remain, nothing is sent. Keys are only in `.env`. Both databases listen only on this computer.

**17. What are the limitations of the redaction?**
It knows the customer's record and a list of ordinary words, and hides unknown words. An ordinary word that is also a name
can still pass. The browser's speech recognition hears everything first. So only fictional data may be used.

**18. What does a LangSmith trace show?**
The steps, decisions and errors by type. Everything that is not known to be harmless is `[hidden]`. Both
traces are public: the [successful call](https://aws.smith.langchain.com/public/4f11bc66-3d9f-4eaf-a732-0b4c600a1828/r/fb9c8eef-0310-4f50-a322-b4ee15f1e20b?start_time=2026-12-28T14%3A19%3A19.626659Z)
and the [failed call](https://aws.smith.langchain.com/public/fb717fda-a706-4a30-bd06-49159049eb56/r/9e68d421-4732-4108-ab4b-06901c20e04e?start_time=2026-12-28T14%3A19%3A19.70778Z).
They used the keyword reader, so they show no model call. Open both links before the interview, because LangSmith keeps traces
only for a limited time.

**19. Why are calls simulated?**
The assignment allows it, and a real line costs money and needs consent and compliance. The integration design shows how a
provider would connect.

**20. Has the model been fine-tuned?**
No. Qwen is used as it is. The ten JSONL examples show how training data would look. Ten are far too few to train with.

**21. What happens to a freed slot?**
The decision agent looks for a waiting customer whose appliance and preferred time fit, by priority and then by waiting
time. The new visit still has to be confirmed.

**22. What if the program stops during a call?**
LangGraph saves the state in PostgreSQL after each step. The call continues at the same place after a restart.

**23. How does it handle Hindi and Hinglish?**
Qwen reads all three. The fixed rules have words in both scripts, and the agent answers in the customer's language. The
live test in the morning of 28 December covered them.

**24. How was it tested?**
With automated tests on real test databases, browser scripts, and separate runs with the real model. Replayed answers are
always named as replays.

**25. Was anything not tested?**
Yes: a real telephone, Docker on this computer, many real speakers, and load. The real Qwen was not tested
again after the last changes to masking and search.

**26. What must change before production?**
Sign-in and roles, a telephone provider, speech recognition under a contract, real approved prices, consent rules, automatic
retries, backups, monitoring, load tests, and an evaluation with real speakers. See
[INTEGRATION_DESIGN.md](INTEGRATION_DESIGN.md).

**27. What was the hardest decision?**
A suggestion from this project: when the agent may act alone. It settles only what it expected, and everything unusual goes to a
person. That means more work for people, but no wrong booking.

**28. Did you use AI tools to build it?**
Answer truthfully. The Git history names the assistant. Be ready to explain any file yourself.
