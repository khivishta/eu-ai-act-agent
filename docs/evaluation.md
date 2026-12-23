# How good are the answers?

The agent is scored on questions in English and French. The expected answers were written from the
text of the law. There are two sets:

| Set | Questions | Purpose |
|---|---|---|
| `first` | 22 | Found the mistakes of the first version |
| `new` | 13 | Written after the agent was changed, to see if the change also helps on other questions |

The second set matters because the change was made after reading the wrong answers of the first set.
A better score on the first set alone could mean that the agent was only adapted to those questions.

## Scores of the first version

Result of 23 December 2026, on the 22 questions of the first set. Model: `openai/gpt-oss-120b`.
The second version is not scored with this model yet.

| Check | What it asks | Score |
|---|---|---|
| `read` | Did the agent read the right part of the law? | 16/20 |
| `cited` | Does the answer cite it? | 16/20 |
| `facts` | Does the answer contain all the key facts? | **14/22** |
| `valid` | Does every citation point to text that was read? | 22/22 |

Why four checks: together they show where an answer goes wrong. If `read` fails, the search or the
model's choice of query is the problem. If `read` is good but `facts` fails, the model did not
use the text well. `cited` and `valid` show if a reader can verify the answer.

The most important score is `facts`. The `valid` score shows that the agent did not invent
citations, but an answer can have valid citations and still be wrong.

Keyword search alone, with the question as the query, finds the right text in its first 5
results for 13 of the 20 questions that have an expected article.

## What went wrong

Wrong answers:

| Question | The agent said | The law says |
|---|---|---|
| Maximum fine for a start-up | The higher of the two amounts | The lower one, Article 99(6) |
| Start date for AI in a medical device | 2 December 2027 | 2 August 2028, Article 113(c)(ii) |
| Hiring system on the market since 2025, never changed | The high-risk rules will apply | Only after a significant design change, Article 111(2) |
| Marking images from a generator launched in January 2026 | From the launch date | By 2 December 2026, Article 111(4) |

Incomplete or imprecise answers:

| Question | What was missing or wrong |
|---|---|
| Credit scoring | The exception for detecting financial fraud, Annex III, point 5(b) |
| CV screening where a human decides | Profiling is always high-risk, Article 6(3) |
| Reporting a serious incident | The two-day limit for some incidents, Article 73(3) |
| Open-source software | Article 50 is about transparency, not biometric surveillance |

**Main pattern:** in five of the eight cases, the agent found the general rule and stopped before
it read the special rule in another paragraph or article. In the other three, it left out or
misread a part of the law.

## What changed in the second version

| Cause of the mistakes | Change |
|---|---|
| The exception was in another paragraph or article | `aiact/links.py` links each rule to its special rules, and the agent gets them together |
| Article 50 was placed in the wrong chapter, so its date was wrong | Each text now shows its chapter and section, as Article 113 uses them for the dates |
| Medical devices got the date of another group of systems | The model must decide first if the system is part of a product (Annex I) or a use listed in Annex III |
| Exceptions in the same text were left out | The model is told to mention words such as "except" and "unless" |

A check without a model: with the links, the texts read for the first set would have included the
expected one for 20 of 20 questions, instead of 16. This shows that the agent gets the right text,
not that it uses it well. The links do not improve keyword search alone.

## How the scoring works

Each question in `evals/questions.json` has:

- `cite`: the part of the law that the answer should use
- `facts`: the key facts, each with a text pattern that recognises it

`evals/run.py` asks the agent each question, saves the answer in `evals/results`, and applies the
four checks. The checks are normal code, so the same answer always gets the same score.

One question has no answer in the law and one is off topic. They have no expected article, so
they do not count for `read` and `cited`.

## Terms

| Term | Meaning here |
|---|---|
| Ground truth | The expected article (`cite`) and key facts (`facts`), written from the law before the agent is scored |
| Retrieval | Finding the right text. `read` measures it |
| Grounding | Basing the answer on text that was read. `valid` checks one part of it: that the cited text was read, not that it supports the claim |
| Deterministic scoring | Scoring by normal code: the same answer always gets the same score |
| LLM as a judge | A second model that scores the answers. It is built, but its verdicts are **not used yet** |

## Why code first, and a judge later

Scoring by code is free, repeatable and easy to explain. But it only looks for words. In the first
run it missed two answers with a mistake and rejected one good answer, and this was only found by
reading them.

`evals/judge.py` adds an LLM as a judge, with DeepEval, to check if the explanation is right:

- It is a different model from the agent's (`qwen/qwen3.8-27b`), because a model can miss its own
  mistakes.
- It gets the question, the answer, the key facts and the text of the law, and gives a score from 0
  to 10 with a reason. The score becomes one of three verdicts: right, incomplete or wrong.
- It must first be compared with the marks of a person, who uses the same three words. If they often
  disagree, its verdicts cannot be trusted. This comparison is not done yet.

The code checks will stay, as they are the part that does not change from one run to the next.

## Run it

You need a Groq key, see [How to use the agent](usage.md).

```shell
uv run python -m evals.run
```

The answers are saved one by one. If the free limit is reached, run the same command later and it
continues. Saved answers are not asked again. After a change to the agent, change `VERSION` in
`evals/run.py`, so that the old answers are kept and can be compared:

```shell
uv run python -m evals.run --version v1
```

Judge the saved answers with the second model, then compare the verdicts with the marks of a person:

```shell
uv run --group judge python -m evals.judge --version v1
uv run --group judge python -m evals.judge --version v1 --compare
```

DeepEval sends usage statistics by default and reads the `.env` file. The program turns both off.

Score the keyword search alone, without a key:

```shell
uv run python -m evals.run --search
```

## Limits of this evaluation

- **Text patterns can miss mistakes.** At first, the answers about open-source software and incident
  reporting passed every check. Their mistakes were found by comparing them with the law.
- **Text patterns can also reject a good answer** that uses unexpected words. This happened with
  the question about fake nude photos.
- **The patterns were corrected after the first run.** The `facts` score went from 15 to 16 when one
  pattern was made wider, and then to 14 when two were made stricter. 14 is also the number of right
  answers found by reading them all.
- **The new questions were written by the same author as the change**, with the law text open.
- **The set is small.** With 22 questions, one answer changes a score by about 5 points.
- **Each question is asked once.** Another run can give different answers.
- **No lawyer has reviewed the expected answers.**
