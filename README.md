# EU AI Act Agent

An LLM agent that answers questions about the EU AI Act, in English or French, and cites the
articles it used.

It works on the amended law: the version of 27 July 2026, which includes the changes made by
Regulation (EU) 2026/1744 (the "Digital Omnibus on AI"). Many articles online still give the
dates of the 2024 text.

**Status:** second version. It answers one question at a time in the terminal. The first version
was tested on 22 questions and some answers were wrong: see [Results](#results).

## Example

```text
> python -m aiact "We use an AI tool to rank job applicants.
  Is it high-risk, and from what date do the rules apply?"

Yes. The AI tool that ranks job applicants falls under Annex III point 4, which lists
“AI systems intended to be used for the recruitment or selection of natural persons … to
analyse and filter job applications, and to evaluate candidates.” Because Annex III is
incorporated by reference in Article 6(2), such systems are classified as **high‑risk AI
systems** [Annex III, point 4] [Article 6(2)].

The substantive obligations for high‑risk AI systems classified under Article 6(2) and
Annex III become applicable on **2 December 2027** [Article 113(c)(i)]. (Other chapters
(e.g., Chapter III Section 4, Chapter V, Chapter VII, Chapter XII, and Article 78) start
earlier on 2 August 2025, but the core high‑risk requirements apply from the date
above.)

Sources (EU AI Act, version of 27 July 2026):
  Annex III, point 4: High-risk AI systems referred to in Article 6(2)
  Article 6(2): Classification rules for high-risk AI systems
  Article 113: Entry into force and application  [changed in July 2026]

This is information, not legal advice.
```

## How it works

```mermaid
flowchart LR
    Q[Question] --> M[Model]
    M -- needs text --> T[Tools: search the law, read an article]
    T --> L[Add the exceptions linked to that text]
    L --> M
    M -- has an answer --> C{Citations match text that was read?}
    C -- yes --> A[Answer with sources]
    C -- no, first time --> M
    C -- no, second time --> W[Answer with a warning]
```

| File | What it does |
|---|---|
| `aiact/law.py` | Splits the official text into passages with exact references, such as Article 5(1) |
| `aiact/search.py` | Finds passages by keywords with BM25, without a database |
| `aiact/links.py` | Links each rule to the special rules that limit or change it |
| `aiact/agent.py` | The LangGraph loop: call the model, run the tools, check the citations |
| `aiact/__main__.py` | The terminal command |
| `evals/run.py` | Asks the test questions and scores the answers |
| `evals/judge.py` | Scores the answers with a second model (DeepEval), not used for the results yet |

Main tools: LangGraph runs the steps, Groq hosts the open model `openai/gpt-oss-120b`, BM25 finds
the text, and uv installs everything. [How the agent works](docs/how-it-works.md) explains how and
why each one is used.

Design choices:

- **The model must read before it answers.** The law changed after most models were trained.
- **Exceptions come with the rule.** The law often puts an exception in another article. Code reads
  these links from the wording of the law, so the agent gets both texts together.
- **Citations are checked by code, not by the model.** An article that does not exist, or that
  was not read, is sent back once for correction. If it is still wrong, the answer has a warning.
- **Reading is limited.** The free Groq plan allows 8,000 tokens per minute, so the agent never
  reads the same text twice and stops after about 3,500 tokens of law.

## Tests

| | What | Why | How |
|---|---|---|---|
| Automatic tests | 36 tests of the code | To know that the law is read completely, that exceptions are linked, and that citations and errors are handled | A scripted model replaces the real one, so they are fast, free and repeatable |
| Evaluation | 35 questions to the real agent | To know if the answers are right, which the tests cannot show | Code compares each answer with the expected article and key facts |

More in [How the code is tested](docs/testing.md) and [How good the answers are](docs/evaluation.md).

## Results

These are the scores of the **first version**, on 22 questions (16 in English and 6 in French) with
expected answers taken from the law text. Model: `openai/gpt-oss-120b`, one run, December 2026.
All checks are made by code. The second version is not scored with this model yet.

| Check | Score |
|---|---|
| Keyword search alone finds the right text in its first 5 results | 13 of 20 |
| The agent read the right text | 16 of 20 |
| The answer cites it | 16 of 20 |
| The answer contains all the key facts | 14 of 22 |
| Every citation points to text that was read | 22 of 22 |

Two questions have no matching article: one that the law does not answer, and one off topic.

**A valid citation does not mean a correct answer.** All 22 answers have valid citations, but
comparing them with the law shows that 4 are wrong and 4 are incomplete or imprecise:

| Wrong answer | Cause |
|---|---|
| Said a start-up pays the higher of two fines, instead of the lower | Did not find Article 99(6) |
| Said an unchanged older system must follow the high-risk rules | Did not find Article 111(2) |
| Gave the wrong date for marking AI images | Placed Article 50 in the wrong chapter and missed Article 111(4) |
| Gave the wrong date for AI in medical devices | Read Article 113, but used the date for another group of systems |

**What changed in the second version:** the agent sees the chapter of each article, gets the
exceptions together with the rule, and must decide which group of high-risk systems applies before
it gives a date. 13 new questions, written after this change, will show if it also helps on
questions that it was not built for.

The test set is small and the text patterns are simple, so these scores are a starting point.
The questions are in `evals/questions.json` and all answers are in `evals/results`.

## Known limits

- Exceptions are linked only if the law names the rule that they change. The agent can still miss
  others, or read an exception and not use it.
- The citation check proves that a cited article exists and was read, not that the answer
  explains it correctly.
- Keyword search can miss an article when the question uses very different words from the law.
- Long questions can take a minute or more on the free plan.
- The agent does not notice when the law changes. The text is [updated by hand](docs/how-it-works.md#data-source-index-and-updates).

## Run it

You need [uv](https://docs.astral.sh/uv/) and a free [Groq](https://console.groq.com/keys) API key.

```shell
git clone https://github.com/khivishta/eu-ai-act-agent.git
cd eu-ai-act-agent
uv sync
```

Copy `.env.example` to `.env` and add your key. Git ignores the `.env` file.

```shell
uv run python -m aiact "Can my company use AI to read emotions at work?"
```

Run the tests, which need no key and no network:

```shell
uv run python -m unittest
```

Score the agent on the test questions. Saved answers are used again, and `--search` scores the
keyword search without a key:

```shell
uv run python -m evals.run
uv run python -m evals.run --search
```

## Guides

- [How to use the agent](docs/usage.md)
- [How the agent works](docs/how-it-works.md)
- [How good the answers are](docs/evaluation.md)
- [How the code is tested](docs/testing.md)

## Roadmap

- [x] Answer one question about the regulation and cite the article
- [x] Test questions with published scores
- [x] Show the chapter of each article and link rules to their exceptions
- [ ] Score the second version, also on new questions
- [ ] Second evaluation with a model as judge (DeepEval): built, to be compared with a person's marks
- [ ] Follow-up questions, risk level and list of obligations for a described AI system
- [ ] Vector search with PostgreSQL and pgvector, compared with BM25
- [ ] MCP server for the search tools
- [ ] Monitoring (Langfuse) and live demo (FastAPI, Docker, Streamlit)

## Source and disclaimer

The files in `data/source` are the consolidated text 02024R1689-20260727 from the Publications
Office of the European Union, in [English and French](https://publications.europa.eu/resource/celex/02024R1689-20260727).
© European Union, EUR-Lex. Consolidated texts are for documentation and have no legal effect.
Only the Official Journal is authentic.

This project is for learning and demonstration. It is not legal advice.
