# Fine-tuning samples

`shramii_training_examples.jsonl` holds ten illustrative examples for supervised training. Each line shows how
a customer's words become the JSON of the detail agent.

**No model was fine-tuned.** The assignment asks only for sample data, and the application uses Qwen as it is.

| Field | Meaning |
| --- | --- |
| `case` | What the example shows |
| `asked` | What the agent had just asked: `menu`, `all`, `problem`, `landmark` or `time` |
| `tomorrow` | The day of the booked visit, which is needed to understand "kal" |
| `customer_text` | The customer's reply |
| `output` | The complete form, `ReplyReading` in `backend/app/agents/types.py` |

- Four replies are in English, three in Hindi and three in Hinglish. All were written for this file, with
  invented places. They contain no names, phone numbers or addresses.
- Nothing is guessed. What the customer did not say is `null` and is listed in `missing_fields`.
- Example 6 has no exact time, because "sometime after lunch, maybe" is not one.
- Example 10 is for completeness. In the application, fixed rules find danger before a model is asked.
- In a real call, places reach the model as markers such as `[PLACE_1]`. Real training data must be masked in
  the same way.

`backend/tests/test_training_examples.py` checks that there are ten lines, that every output fits the form,
and that the application's fixed checks accept it:

```powershell
cd backend
uv run python -m pytest tests/test_training_examples.py
```
