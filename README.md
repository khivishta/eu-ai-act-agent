# EU AI Act Agent

An LLM agent that answers questions about the EU AI Act and cites the articles it used.

**Status:** early development. Nothing to run yet.

## What it will do

1. Take a description of an AI system, such as "a tool that ranks job applicants".
2. Ask follow-up questions when details are missing.
3. Find the relevant articles of the regulation.
4. Suggest a risk level and list the obligations, with a source for each one.

Answers will be available in English and French.

## Planned stack

| Part | Technology |
|---|---|
| Agent | LangGraph |
| Tools | Model Context Protocol (MCP) |
| Document search | PostgreSQL with pgvector |
| Evaluation | DeepEval |
| Monitoring | Langfuse |
| API and demo | FastAPI, Docker, Streamlit |

## Roadmap

- [ ] Answer one question about the regulation and cite the article
- [ ] Multi-step agent with follow-up questions
- [ ] MCP server for the search tools
- [ ] Evaluation set with published scores
- [ ] Monitoring and live demo

## Setup

Copy `.env.example` to `.env` and add your own Groq API key. The `.env` file is ignored by Git.

## Disclaimer

This project is for learning and demonstration. It is not legal advice.
