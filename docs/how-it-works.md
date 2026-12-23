# How the agent works

This guide explains the steps, tools and libraries behind one answer.

## Libraries and services

| Name | Role | Why it was chosen |
|---|---|---|
| LangGraph | Runs the agent as steps connected by arrows | The agent needs loops: search again, or correct an answer |
| Groq | Hosts the language model (`openai/gpt-oss-120b` by default) | Free plan, and the model can call tools |
| langchain-groq | Connects LangGraph to Groq | Standard connector |
| BM25 | Ranks passages by keywords, written in plain Python | No database needed, and a baseline for vector search later |
| uv | Installs Python and the libraries | One command, with exact versions in `uv.lock` |

## Step 0: prepare the law

`aiact/law.py` reads the official files in `data/source` and splits them into passages of up to
about 1,500 characters. Each passage keeps:

- its exact reference, such as `Article 5(1)` or `Annex III, point 4`
- its title and text
- whether Regulation (EU) 2026/1744 changed it

The program does this each time it starts. Tests check that no text is lost.

## Step 1: `model`

The model receives the rules, today's date, the question and everything read so far.
It then does one of two things:

- asks for a tool, and the agent goes to step 2
- writes an answer, and the agent goes to step 3

## Step 2: `tools`

| Tool | Input | Result |
|---|---|---|
| `search_law` | Keywords and a language (`en` or `fr`) | The 5 best passages |
| `read_section` | A reference, such as `Article 113`, and a language | That article, annex or paragraph, up to about 6,000 characters |

The results go back to step 1. To stay within Groq's free limits, the same text is not sent
twice. After 5 rounds of tools, or once 16,000 characters have been read, the agent tells the
model to answer with what it has.

## Step 3: `check`

Normal code, not the model, checks the citations in the answer:

1. Is there at least one citation in square brackets?
2. Does each citation match a passage that was read?

If not, the model gets one chance to correct the answer. If it is still wrong, the answer is
shown with a warning. Off-topic questions skip this check and get a fixed message.

This check proves that the cited text exists and was read. It does not prove that the answer
explains it correctly.

## What the agent remembers

LangGraph passes this state from step to step:

| Field | Content |
|---|---|
| `messages` | The question, tool requests, tool results and answers |
| `passages` | Every passage read |
| `tool_rounds` | How many times the tools were used |
| `tries` | How many answers were checked |
| `problem` | What is wrong with the citations, or empty |

The state lasts for one question. The agent does not remember earlier questions.

## Example

Question: "We use an AI tool to rank job applicants. Is it high-risk, and from what date do the
rules apply?"

1. `model` asks for `search_law("ranking job applicants high-risk AI")`.
2. `tools` returns 5 passages, including Annex III, point 4 and Article 6(2).
3. `model` asks for `read_section("Article 113")` to find the dates.
4. `tools` returns Article 113.
5. `model` answers: high-risk, and the rules apply from 2 December 2027.
6. `check` confirms that all the cited passages were read.

The model chooses its own searches, so the steps can differ from one run to the next.
