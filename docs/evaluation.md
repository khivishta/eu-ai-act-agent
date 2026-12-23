# How good are the answers?

The agent is scored on 22 questions in English and French. The expected answers were written
from the text of the law.

## Scores

Result of 23 December 2026, all 22 questions answered. Model: `openai/gpt-oss-120b`.

| Check | What it asks | Score |
|---|---|---|
| `read` | Did the agent read the right part of the law? | 16/20 |
| `cited` | Does the answer cite it? | 16/20 |
| `facts` | Does the answer contain all the key facts? | **16/22** |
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

## How the scoring works

Each question in `evals/questions.json` has:

- `cite`: the part of the law that the answer should use
- `facts`: the key facts, each with a text pattern that recognises it

`evals/run.py` asks the agent each question, saves the answer in `evals/results`, and applies the
four checks. The checks are normal code, so the same answer always gets the same score.

One question has no answer in the law and one is off topic. They have no expected article, so
they do not count for `read` and `cited`.

## Run it

You need a Groq key, see [How to use the agent](usage.md).

```shell
uv run python -m evals.run
```

The answers are saved one by one. If the free limit is reached, run the same command later and it
continues. Saved answers are not asked again: after a change to the agent, delete the results file
to test it again.

Score the keyword search alone, without a key:

```shell
uv run python -m evals.run --search
```

## Limits of this evaluation

- **Text patterns can miss mistakes.** The answers about open-source software and incident
  reporting passed every check. Their mistakes were found by comparing them with the law.
- **Text patterns can also reject a good answer** that uses unexpected words. This happened with
  the question about fake nude photos. The pattern was corrected after the run, which changed the
  `facts` score from 15 to 16.
- **The set is small.** With 22 questions, one answer changes a score by 5 points.
- **Each question is asked once.** Another run can give different answers.
- **No lawyer has reviewed the expected answers.**
