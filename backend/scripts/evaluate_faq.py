"""Measure the FAQ search with the labelled questions. No request is sent to a model.

    python -m scripts.evaluate_faq                  print the results
    python -m scripts.evaluate_faq --save before    also save them in data/evaluation/results

The search gets only the customer's own words here. In a call it also gets the question in English,
which the language model writes.
"""

import argparse
import json
import sys
from typing import Any

from app.core.config import REPO_ROOT
from app.rag.knowledge import search

EVALUATION = REPO_ROOT / "data" / "evaluation"
Json = dict[str, Any]
SETS = {
    "first 40": ("faq_questions.json", None),
    "second visit": ("faq_questions.json", "second_visit"),
    "second 40": ("faq_unseen_questions.json", None),
    "tuning 60": ("faq_tuning_questions_1.json", None),
    "tuning 40": ("faq_tuning_questions_2.json", None),
    "second tuning 60": ("faq_tuning_questions_3.json", None),
    # Written after the search was finished, so only this one gives a fair result
    "final 60": ("faq_final_questions.json", None),
}


def evaluate(name: str) -> Json:
    """An entry is right only if it is the best one. Any entry for an unknown question is wrong."""
    file, part = SETS[name]
    questions: Json = json.loads((EVALUATION / file).read_text(encoding="utf-8"))
    questions = questions[part] if part else questions
    right, wrong, missed, passed_on = 0, [], [], 0
    for row in questions["answerable"]:
        found = search(row["question"], None, row["booked_appliance"])
        ids = [entry.id for entry in found.entries]
        if not ids:
            missed.append(f"{row['question']} ({row['expected']}): {found.reason}")
        elif ids[0] == row["expected"]:
            right += 1
        else:
            wrong.append(f"{row['question']} ({row['expected']}): {ids}")
    for row in questions["not_answerable"]:
        if ids := [e.id for e in search(row["question"], None, row["booked_appliance"]).entries]:
            wrong.append(f"{row['question']} (unknown): {ids}")
        else:
            passed_on += 1
    known, unknown = len(questions["answerable"]), len(questions["not_answerable"])
    return {
        "set": name,
        "found": f"{right} of {known}",
        "recall": round(right / known, 2),
        "precision": round(right / (right + len(wrong)), 2) if right or wrong else None,
        "false_positives": wrong,
        "unknown_passed_to_a_person": f"{passed_on} of {unknown}",
        "missed": missed,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--save", metavar="NAME")
    save = parser.parse_args().save
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    results = [evaluate(name) for name in SETS]
    print(json.dumps(results, ensure_ascii=False, indent=2))
    if save:
        path = EVALUATION / "results" / f"faq_search_{save}.json"
        path.write_text(
            json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
        )


if __name__ == "__main__":
    main()
