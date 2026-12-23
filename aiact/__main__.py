"""Ask one question from the terminal: python -m aiact "your question"."""

import os
import sys
from pathlib import Path

ENV_FILE = Path(__file__).resolve().parent.parent / ".env"


def load_env() -> None:
    """Read KEY=value lines from .env, without replacing values that are already set."""
    if not ENV_FILE.exists():
        return
    for line in ENV_FILE.read_text(encoding="utf-8-sig").splitlines():
        name, separator, value = line.partition("=")
        if separator and not name.lstrip().startswith("#"):
            os.environ.setdefault(name.strip(), value.strip().strip("\"'"))


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    question = " ".join(sys.argv[1:]).strip()
    if not question:
        print('Usage: python -m aiact "Can my company use AI to read emotions at work?"')
        return 2
    load_env()
    if not os.environ.get("GROQ_API_KEY"):
        print("No Groq key found. Copy .env.example to .env and add your key.")
        return 2

    # Imported here so that the messages above are instant.
    from groq import APIError, RateLimitError

    from aiact.agent import ask

    try:
        answer = ask(question)
    except RateLimitError:
        print("The free Groq limit is reached. Wait a while, then try again.")
        return 1
    except APIError as error:
        print(f"Groq could not answer: {error.message}")
        return 1
    print(f"\n{answer.text}\n")
    if answer.sources:
        print("Sources (EU AI Act, version of 27 July 2026):")
        for source in answer.sources:
            note = "  [changed in July 2026]" if source.amended else ""
            print(f"  {source.reference}: {source.title}{note}")
    if answer.problem:
        print(f"\nWarning: citations could not be checked. {answer.problem}")
    print("\nThis is information, not legal advice.")
    return 1 if answer.problem else 0


if __name__ == "__main__":
    sys.exit(main())
