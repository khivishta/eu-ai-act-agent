"""Score the saved answers with a second model as the judge, using DeepEval.

    python -m evals.judge              judge the saved answers that have no verdict yet
    python -m evals.judge --compare    compare the verdicts with the marks of a person

The judge is a different model from the agent's, because a model can miss its own mistakes. Its
verdicts are only useful if they agree with the marks of a person, so check `--compare` first.
"""

import argparse
import json
import os
import sys
from collections import Counter

from aiact import agent, law
from aiact.__main__ import load_env
from evals import run

JUDGE_MODEL = "qwen/qwen3.8-27b"
MAX_LAW_CHARS = 9000  # to stay within the free limit of tokens per minute

# Highest score (from 0 to 10) and meaning of each verdict. A person uses the same meanings.
VERDICTS = {
    "wrong": (3, "The conclusion, a date or an amount is wrong."),
    "incomplete": (
        7,
        "The conclusion is right, but a condition, exception or detail is missing or not exact.",
    ),
    "right": (10, "The conclusion is right, and nothing important is missing."),
}
STEPS = [
    "Read the context, which is the text of the law, and the expected output, which lists the key "
    "facts of a right answer.",
    "Check if the conclusion, the dates and the amounts in the actual output are right.",
    "Check if a key fact, condition or exception from the expected output is missing.",
    "Check if the actual output says something about the law that the context contradicts.",
    "Do not lower the score for style, length, language or extra information. If the context is "
    "not enough to check an extra statement, ignore that statement.",
]


def verdict(score: float) -> str:
    """Turn a score from 0 to 10 into a verdict."""
    return next(name for name, (highest, _) in VERDICTS.items() if score <= highest)


def law_text(question: dict, answer: str) -> list[str]:
    """The expected article first, then the other articles that the answer cites."""
    keys = law.find_references(question["cite"]) if question["cite"] else []
    passages: list[law.Passage] = []
    for key in keys + agent.cited_keys(answer):
        for section in law.load(question["language"]):
            passages += [p for p in section.passages if agent.matches(key, p) and p not in passages]
    texts, size = [], 0
    for passage in passages:
        size += len(passage.text)
        if texts and size > MAX_LAW_CHARS:
            break
        texts.append(f"[{passage.reference}] {passage.title}\n{passage.text}")
    return texts or ["No article of the law answers this question."]


def create_metric():
    """Build the DeepEval metric. DeepEval reads these settings when it is imported."""
    os.environ["DEEPEVAL_TELEMETRY_OPT_OUT"] = "1"  # send no usage statistics
    os.environ["DEEPEVAL_DISABLE_DOTENV"] = "1"  # do not read the key from .env
    from deepeval.metrics import GEval
    from deepeval.metrics.g_eval import Rubric
    from deepeval.models import DeepEvalBaseLLM
    from deepeval.test_case import SingleTurnParams
    from langchain_groq import ChatGroq

    class Judge(DeepEvalBaseLLM):
        def load_model(self):
            return ChatGroq(
                model=JUDGE_MODEL, temperature=0, max_retries=5, reasoning_format="hidden"
            )

        def generate(self, prompt: str) -> str:
            return self.model.invoke(prompt).text

        async def a_generate(self, prompt: str) -> str:
            return self.generate(prompt)

        def get_model_name(self) -> str:
            return JUDGE_MODEL

    lowest, rubric = 0, []
    for highest, meaning in VERDICTS.values():
        rubric.append(Rubric(score_range=(lowest, highest), expected_outcome=meaning))
        lowest = highest + 1
    return GEval(
        name="Correctness",
        evaluation_steps=STEPS,
        evaluation_params=[
            SingleTurnParams.INPUT,
            SingleTurnParams.ACTUAL_OUTPUT,
            SingleTurnParams.EXPECTED_OUTPUT,
            SingleTurnParams.CONTEXT,
        ],
        rubric=rubric,
        model=Judge(JUDGE_MODEL),
        async_mode=False,
    )


def judge_all(questions: list[dict], results: dict, verdicts: dict, path) -> None:
    from groq import RateLimitError

    metric = create_metric()
    from deepeval.test_case import LLMTestCase

    for question in questions:
        name = question["id"]
        if name in verdicts or name not in results:
            continue
        answer = results[name]["answer"]
        case = LLMTestCase(
            input=question["question"],
            actual_output=answer or "(no answer)",
            expected_output="Key facts: " + "; ".join(question["facts"]),
            context=law_text(question, answer),
        )
        try:
            metric.measure(case, _show_indicator=False)
        except RateLimitError as error:
            print(f"Stopped at the limit of the free plan. Run again later.\n{error}")
            return
        score = round(metric.score * 10, 1)
        verdicts[name] = {"verdict": verdict(score), "score": score, "reason": metric.reason}
        path.write_text(json.dumps(verdicts, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"  {name}: judged", flush=True)


def agreement(human: dict[str, str], judge: dict[str, str]) -> tuple[int, int, float]:
    """Number of equal verdicts, number compared, and Cohen's kappa.

    Kappa removes the agreement that is expected by chance: 1 is perfect, 0 is no better than
    chance. It matters here because most answers are right, so always saying "right" would also
    agree often.
    """
    names = [name for name, mark in human.items() if mark in VERDICTS and name in judge]
    if not names:
        return 0, 0, 0.0
    equal = sum(human[name] == judge[name] for name in names)
    people, models = Counter(human[n] for n in names), Counter(judge[n] for n in names)
    chance = sum(people[mark] * models[mark] for mark in VERDICTS) / len(names) ** 2
    kappa = 1.0 if chance == 1 else (equal / len(names) - chance) / (1 - chance)
    return equal, len(names), kappa


def print_comparison(human: dict[str, str], verdicts: dict) -> None:
    judge = {name: item["verdict"] for name, item in verdicts.items()}
    equal, total, kappa = agreement(human, judge)
    print(f"The judge agrees with the person on {equal} of {total} answers (kappa {kappa:.2f}).")
    for name, mark in human.items():
        if mark in VERDICTS and judge.get(name, mark) != mark:
            print(f"  {name}: person {mark}, judge {judge[name]}. {verdicts[name]['reason']}")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--version", default=run.VERSION, help="judge the answers of this version")
    parser.add_argument("--compare", action="store_true", help="compare with the marks of a person")
    options = parser.parse_args()
    folder = run.FOLDER / "results"
    name = f"{options.version}_{agent.DEFAULT_MODEL.replace('/', '_')}.json"
    path = folder / f"judge_{name}"
    verdicts = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    if options.compare:
        human = json.loads((folder / f"human_{name}").read_text(encoding="utf-8"))
        print_comparison(human, verdicts)
        return
    load_env()
    results = json.loads((folder / name).read_text(encoding="utf-8"))
    judge_all(run.load_questions(), results, verdicts, path)
    print(f"{len(verdicts)} of {len(results)} answers judged.")


if __name__ == "__main__":
    main()
