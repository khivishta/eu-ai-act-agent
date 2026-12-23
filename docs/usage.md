# How to use the agent

The agent runs in a terminal on your computer. It is not deployed online yet.

## Install

You need Git, [uv](https://docs.astral.sh/uv/) and a free [Groq API key](https://console.groq.com/keys).

```shell
git clone https://github.com/khivishta/eu-ai-act-agent.git
cd eu-ai-act-agent
uv sync
```

`uv sync` installs the libraries inside the project folder.

## Add your key

1. Copy `.env.example` to a new file named `.env`.
2. Paste your key after `GROQ_API_KEY=`, without spaces or quotes.
3. Save the file.

Git ignores `.env`, so the key is not uploaded. Never put the key in another file.

## Ask a question

Run this from the project folder, with the question in quotes:

```shell
uv run python -m aiact "Is an AI system that calculates credit scores for people high-risk?"
```

In French:

```shell
uv run python -m aiact "Dois-je former mon personnel si nous utilisons ChatGPT au travail ?"
```

Tips for better answers:

- Say what the system does and who uses it.
- Say if you make the system (provider) or only use it (deployer). The duties are different.
- Ask one thing at a time. The agent does not remember earlier questions.

## Read the answer

| Part | Meaning |
|---|---|
| Text with `[Article 5(1)(f)]` | The answer, with the place in the law for each claim |
| `Sources` | The cited articles and their titles |
| `[changed in July 2026]` | Regulation (EU) 2026/1744 changed this text |
| `Warning: citations could not be checked` | A citation is missing or does not match what was read. Do not rely on this answer |

No warning does not mean that the answer is right. Open the cited article and check it. The
[evaluation](evaluation.md) shows the kinds of mistakes the agent makes.

## Use another model

Add a line to `.env` with the name of a Groq model that can call tools:

```text
GROQ_MODEL=openai/gpt-oss-20b
```

The published scores are only for the default model, `openai/gpt-oss-120b`.

## Common problems

| Message or problem | What to do |
|---|---|
| `No Groq key found` | Check that the file is named `.env`, is in the project folder and is saved |
| `The free Groq limit is reached` | Wait, then try again. Groq limits use per minute and per day |
| `Groq could not answer` | Read the reason after it. An invalid key is a common cause |
| The answer takes a minute or more | The agent is waiting for the free limit per minute |
| `No module named aiact` | Run the command from the project folder |
| `uv` is not recognised | Close the terminal and open a new one after installing uv |

## Deployment

Not available yet. An API (FastAPI), a container (Docker) and an online demo (Streamlit) are
planned. Instructions will be added when they are built and tested.
