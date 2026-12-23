"""Score the agent on the questions in questions.json.

    python -m evals.run            ask the questions that have no saved answer, then score all
    python -m evals.run --search   score the keyword search alone (no key, no network)

Answers are saved after each question, so a run can stop at the daily limit of the free plan
and continue later. Delete the results file to start again.

Four checks are made by code, so they give the same result every time:
  read    the agent read the right part of the law
  cited   the answer cites it
  facts   the answer contains the key facts, found with a text pattern
  valid   every citation points to text that the agent read
"""

import argparse
import json
import os
import re
import sys
import time
import unicodedata
from pathlib import Path

from aiact import agent, law, search
from aiact.__main__ import load_env

FOLDER = Path(__file__).resolve().parent
CHECKS = ("read", "cited", "facts", "valid")


def load_questions() -> list[dict]:
    return json.loads((FOLDER / "questions.json").read_text(encoding="utf-8"))


def normalize(text: str) -> str:
    """Make typographic variants equal: hyphens, apostrophes and special spaces."""
    text = unicodedata.normalize("NFKC", text).lower()
    text = re.sub(r"[\u2010-\u2015]", "-", text).replace("\u2019", "'")
    return re.sub(r"\s+", " ", text)


def missing_facts(question: dict, answer: str) -> list[str]:
    text = normalize(answer)
    return [fact for fact, pattern in question["facts"].items() if not re.search(pattern, text)]


def score(question: dict, result: dict) -> dict[str, bool | None]:
    """Return True or False per check, or None when a check does not apply."""
    expected = law.find_references(question["cite"])[0] if question["cite"] else None
    read = [law.find_references(reference)[0] for reference in result["read"]]
    cited = agent.cited_keys(result["answer"])
    return {
        "read": expected in read if expected else None,
        "cited": expected in _with_plain_article(cited) if expected else None,
        "facts": not missing_facts(question, result["answer"]),
        "valid": not result["problem"],
    }


def _with_plain_article(keys: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """Article 113 has no numbered paragraphs, so "Article 113(c)" also counts for it."""
    return keys + [(section_id, "") for section_id, number in keys if number.isalpha()]


def ask_all(questions: list[dict], results: dict, path: Path) -> None:
    from groq import BadRequestError, RateLimitError

    model = agent.create_model()
    for question in questions:
        if question["id"] in results:
            continue
        start = time.time()
        try:
            answer = agent.ask(question["question"], model)
        except RateLimitError as error:
            print(f"Stopped at the limit of the free plan. Run again later.\n{error}")
            return
        except BadRequestError as error:
            if not agent.is_malformed_reply(error):
                raise
            answer = agent.Answer("", [], "The model sent a malformed reply three times.")
        results[question["id"]] = {
            "answer": answer.text,
            "read": [passage.reference for passage in answer.read],
            "problem": answer.problem,
            "seconds": round(time.time() - start),
        }
        path.parent.mkdir(exist_ok=True)
        path.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"  {question['id']}: {results[question['id']]['seconds']}s", flush=True)


def print_scores(questions: list[dict], results: dict) -> None:
    marks = {True: "yes", False: "NO", None: "-"}
    totals = {check: [] for check in CHECKS}
    print(f"\n{'question':<20}" + "".join(f"{check:>7}" for check in CHECKS))
    for question in questions:
        if question["id"] not in results:
            continue
        result = results[question["id"]]
        scores = score(question, result)
        for check in CHECKS:
            if scores[check] is not None:
                totals[check].append(scores[check])
        missing = "; ".join(missing_facts(question, result["answer"]))
        row = "".join(f"{marks[scores[check]]:>7}" for check in CHECKS)
        print(f"{question['id']:<20}{row}" + (f"   missing: {missing}" if missing else ""))
    print(f"{'total':<20}" + "".join(f"{sum(v)}/{len(v)}".rjust(7) for v in totals.values()))
    print(f"\n{len(results)} of {len(questions)} questions answered.")


def print_search_scores(questions: list[dict], limit: int = 5) -> None:
    """Use the question itself as the search query."""
    found = 0
    questions = [question for question in questions if question["cite"]]
    for question in questions:
        passages = search.index(question["language"]).search(question["question"], limit)
        expected = law.find_references(question["cite"])[0]
        hit = expected in [passage.key for passage in passages]
        found += hit
        print(f"{question['id']:<20} {'yes' if hit else 'NO'}")
    print(f"Right text in the first {limit} results: {found}/{len(questions)}")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--search", action="store_true", help="score the keyword search alone")
    options = parser.parse_args()
    questions = load_questions()
    if options.search:
        print_search_scores(questions)
        return
    load_env()
    model_name = os.environ.get("GROQ_MODEL") or agent.DEFAULT_MODEL
    path = FOLDER / "results" / f"{model_name.replace('/', '_')}.json"
    results = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    ask_all(questions, results, path)
    print_scores(questions, results)


if __name__ == "__main__":
    main()
