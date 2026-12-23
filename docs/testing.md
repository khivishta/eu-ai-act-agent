# How the code is tested

There are two kinds of checks:

| | Automatic tests | [Evaluation](evaluation.md) |
|---|---|---|
| Question | Does the code work as intended? | Are the answers right? |
| Uses the real model | No | Yes |
| Needs a key and internet | No | Yes |
| Time | A few seconds | Several minutes |

## Run the tests

From the project folder:

```shell
uv run python -m unittest
```

The last line should be `OK`. To run one file:

```shell
uv run python -m unittest tests.test_law
```

## What the 36 tests check, and why

### Reading the law: `tests/test_law.py` (7 tests)

If the text is read badly, every answer after it can be wrong.

| Test | Why | How |
|---|---|---|
| No text is lost | The first version of the reader silently dropped whole paragraphs | Counts every letter of each article and compares it with the official file |
| Same articles in both languages | A missing article in one language would give different answers | Compares the lists: 119 articles and 14 annexes |
| Every article has a title and text | The search uses both | Checks each one |
| July 2026 changes are included | The 2024 text has old dates | Looks for the new dates in Article 113 and for the new Article 4a |
| Powers of ten are kept | 10^25 could become 1025 when the format is removed | Looks for 10^25 in Article 51 |
| Every article has the right chapter | A wrong chapter gives a wrong date | Checks known articles in both languages, and that no article is without a chapter |
| References have the right form | Citations are compared with them | Looks for known examples, such as Annex III, point 4 |

### Links to exceptions: `tests/test_links.py` (5 tests)

The first version gave wrong answers because it did not read the exception.

| Test | Why | How |
|---|---|---|
| Known exceptions are linked | The links are found by text patterns, which can miss some | Checks 8 rules with a known exception |
| Other references are ignored | An article can be named without being changed | Checks two examples that must not be linked |
| Links point to existing text | A wrong number would link to nothing | Checks every link in both languages |
| Links work in French | They are read from the English text | Reads the exception of Article 99(3) in French |
| A text is not linked to itself | It would be sent twice | Reads a full article |

### Search and agent: `tests/test_agent.py` (15 tests)

| Test | Why | How |
|---|---|---|
| References are recognised (2 tests) | "Article 4 bis" in French is "Article 4a" in English | Reads examples in both languages, and every reference in the law |
| Search finds the right article (2 tests) | The agent cannot answer from text that it does not find | Runs 7 queries with a known article, and one with unknown words |
| Citations are checked (4 tests) | A model can invent an article or cite it badly | Gives good and bad citations. Bad ones must get one more try, then a warning |
| Errors are handled (3 tests) | A bad reply from the model stopped the first evaluation run | Sends wrong arguments, a malformed reply and an unknown error |
| Reading is limited (2 tests) | The free plan has a limit per minute, and a loop could never end | Asks for too many searches, and for the same article twice |
| Exceptions come with the rule | The model did not look for them by itself | Reads two fines and checks that each exception is shown once |
| Off-topic questions stop at once | They should not use the free requests | Asks about pizza |

### Scoring: `tests/test_evals.py` (5 tests)

A mistake in the scoring would give false results.

| Test | Why | How |
|---|---|---|
| Questions are complete | A typing mistake would make a question impossible to pass | Checks that each expected article exists |
| Good and bad answers get the right score (2 tests) | The score must be able to say yes and no | Scores one good and one bad answer |
| Articles without numbered paragraphs | Article 113(c) must count as Article 113 | Scores such a citation |
| Special characters do not matter | Models use special hyphens and spaces | Scores a text that contains them |

### Judge: `tests/test_judge.py` (4 tests)

| Test | Why | How |
|---|---|---|
| Every score has a verdict | A gap in the scale would stop the run | Checks the lowest and highest score of each verdict |
| The judge gets the right text | Without the law, it would judge from memory | Checks that the expected article comes first, then the cited ones |
| Questions without an article | They have no text to show | Checks that the judge is told so |
| Agreement with a person | A judge that always says "right" would agree often by chance | Compares it with a perfect judge |

## How the agent is tested without a model

The tests replace the model with a `ScriptedModel`, which returns prepared replies. This makes
the tests fast, free and repeatable, and makes it possible to test rare cases, such as a model that
cites an article that does not exist.

## What the tests do not prove

They do not show that the real model gives right answers. The evaluation measures that.
The tests are run by hand: they do not run automatically on GitHub yet.
