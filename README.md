# EU AI Act Agent

An LLM agent that answers questions about the EU AI Act, in English or French, and cites the
articles it used.

It works on the amended law: the version of 27 July 2026, which includes the changes made by
Regulation (EU) 2026/1744 (the "Digital Omnibus on AI"). Many articles online still give the
dates of the 2024 text.

**Status:** first version. It answers one question at a time in the terminal.

## Example

```text
> python -m aiact "We use an AI tool to rank job applicants. Is it high-risk, and from what date do the rules apply?"

Yes. The AI tool that ranks job applicants falls under Annex III point 4, which lists “AI systems intended to be used for the recruitment or selection of natural persons … to analyse and filter job applications, and to evaluate candidates.” Because Annex III is incorporated by reference in Article 6(2), such systems are classified as **high‑risk AI systems** [Annex III, point 4] [Article 6(2)].

The substantive obligations for high‑risk AI systems classified under Article 6(2) and Annex III become applicable on **2 December 2027** [Article 113(c)(i)]. (Other chapters (e.g., Chapter III Section 4, Chapter V, Chapter VII, Chapter XII, and Article 78) start earlier on 2 August 2025, but the core high‑risk requirements apply from the date above.)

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
    T --> M
    M -- has an answer --> C{Citations match text that was read?}
    C -- yes --> A[Answer with sources]
    C -- no, first time --> M
    C -- no, second time --> W[Answer with a warning]
```

| File | What it does |
|---|---|
| `aiact/law.py` | Splits the official text into passages with exact references, such as Article 5(1) |
| `aiact/search.py` | Finds passages by keywords with BM25, without a database |
| `aiact/agent.py` | The LangGraph loop: call the model, run the tools, check the citations |
| `aiact/__main__.py` | The terminal command |

Design choices:

- **The model must read before it answers.** The law changed after most models were trained.
- **Citations are checked by code, not by the model.** An article that does not exist, or that
  was not read, is sent back once for correction. If it is still wrong, the answer has a warning.
- **Reading is limited.** The free Groq plan allows 8,000 tokens per minute, so the agent never
  reads the same text twice and stops after about 4,000 tokens of law.

## Known limits

- The check proves that a cited article exists and was read. It does not prove that the answer
  explains it correctly. Measuring that is the next step.
- Answers can leave out conditions or exceptions that are in a nearby paragraph.
- Keyword search can miss an article when the question uses very different words from the law.
- Long questions can take a minute or more on the free plan.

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

## Roadmap

- [x] Answer one question about the regulation and cite the article
- [ ] Evaluation set with published scores (DeepEval)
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
