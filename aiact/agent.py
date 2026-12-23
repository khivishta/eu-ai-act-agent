"""The agent: a LangGraph loop that reads the law, answers, and checks its own citations.

    question -> model -> tools -> model -> ... -> check citations -> answer
                  ^                                      |
                  +------- one more try if they fail ----+
"""

import operator
import os
import re
from dataclasses import dataclass, field
from datetime import date
from typing import Annotated, Literal, TypedDict

from groq import BadRequestError
from langchain_core.messages import AIMessage, AnyMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import tool
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.types import RetryPolicy

from aiact import law, links, search

DEFAULT_MODEL = "openai/gpt-oss-120b"
MAX_TOOL_ROUNDS = 5
MAX_TRIES = 2
# Groq's free plan allows 8,000 tokens per minute, and one token is about 4 characters.
MAX_SECTION_CHARS = 6000
MAX_READ_CHARS = 14000

SPECIAL_RULES = "Special rules that limit or change the text above:"
OUT_OF_SCOPE = "OUT_OF_SCOPE"
OUT_OF_SCOPE_MESSAGE = (
    "I can only answer questions about the EU AI Act.\n"
    "Je réponds uniquement aux questions sur le règlement européen sur l'IA."
)

PROMPT = """You answer questions about the EU AI Act (Regulation (EU) 2024/1689).
Today is {today}. The text you can search is the version of 27 July 2026.

Rules:
- Search the law before you answer. Never answer from memory: the law changed in July 2026.
- If one search is not enough, search again with other words, or read a full article.
- If the question is about what applies now or from when, read Article 113 for the dates. It
  sets them by chapter and section: use the chapter shown with each text, do not guess it.
- An AI system can be high-risk in two ways, with different dates: as part of a product under
  Article 6(1) and Annex I, or for a use listed in Annex III under Article 6(2). Decide which
  one fits before you give a date.
- Some results come with special rules that limit or change them. Check each one. If it fits
  the question, it decides the answer.
- Put a citation after each claim, in square brackets. Copy the reference that the tools show,
  such as [Article 5(1)] or [Annex III, point 4]. You may add the letter of a point after it,
  as in [Article 5(1)(f)]. Only cite text that you have read with the tools.
- Check who and what each article covers before you use it. Articles 8 to 27 are only for
  high-risk AI systems: do not apply them to other systems.
- Say only what the text says. Do not make a duty stronger. If the text that you use has an
  exception ("except", "unless", "only if"), say it in the answer.
- If the law does not answer the question, or facts are missing, say so and cite the closest
  text that you read.
- If the question has nothing to do with the EU AI Act, reply only with {out_of_scope}.
- Answer in the language of the question, in plain words, in at most 200 words.
- This is information, not legal advice. Do not add a disclaimer: the program shows one."""


@tool
def search_law(query: str, language: Literal["en", "fr"]) -> list[law.Passage]:
    """Search the EU AI Act by keywords.

    Args:
        query: Words that the law itself would use, such as "emotion recognition workplace".
        language: Language of the query and of the text to search.
    """
    return search.index(language).search(query)


@tool
def read_section(reference: str, language: Literal["en", "fr"]) -> list[law.Passage]:
    """Read one article or annex of the EU AI Act, or one paragraph of it.

    Args:
        reference: For example "Article 113", "Article 6(2)" or "Annex III".
        language: Language of the text to read.
    """
    found = law.find_references(reference)
    if not found:
        return []
    section_id, number = found[0]
    passages: list[law.Passage] = []
    size = 0
    for section in law.load(language):
        for passage in section.passages:
            if passage.section_id == section_id and number in ("", passage.key[1]):
                size += len(passage.text)
                if passages and size > MAX_SECTION_CHARS:
                    return passages
                passages.append(passage)
    return passages


TOOLS = {item.name: item for item in (search_law, read_section)}


class State(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]
    passages: Annotated[list[law.Passage], operator.add]  # everything the agent has read
    tool_rounds: Annotated[int, operator.add]
    tries: Annotated[int, operator.add]
    problem: str


@dataclass(frozen=True)
class Answer:
    text: str
    sources: list[law.Passage]  # passages that the answer cites
    problem: str  # empty if every citation was checked
    read: list[law.Passage] = field(default_factory=list)  # everything the agent read


def cited_keys(text: str) -> list[tuple[str, str]]:
    """References written in brackets. Some models use 【】 instead of []."""
    brackets = re.findall(r"[\[【]([^\]】]+)[\]】]", text)
    return list(dict.fromkeys(key for item in brackets for key in law.find_references(item)))


def matches(key: tuple[str, str], passage: law.Passage) -> bool:
    """Check that a citation points to this passage.

    "Article 5" matches any part of Article 5. "Article 113(c)" is right, because Article 113
    has no numbered paragraphs, but "Article 5(f)" is not: it should be "Article 5(1)(f)".
    """
    section_id, number = key
    if passage.section_id != section_id:
        return False
    if number.isalpha() and not passage.key[1]:
        return True
    return number in ("", passage.key[1])


def find_problem(text: str, passages: list[law.Passage]) -> str:
    """Return what is wrong with the citations, or an empty string.

    This proves that the cited text exists and was read. It does not prove that the answer
    explains that text correctly.
    """
    if text.strip() == OUT_OF_SCOPE:
        return ""
    keys = cited_keys(text)
    if not keys:
        return "The answer has no citation in square brackets."
    wrong = [key for key in keys if not any(matches(key, passage) for passage in passages)]
    if wrong:
        return f"These citations do not match any text that was read: {_names(wrong)}."
    return ""


def _names(keys: list[tuple[str, str]]) -> str:
    """Write keys such as ("art_5", "f") as "Article 5(f)"."""
    kinds = {"art": "Article", "anx": "Annex"}
    names = []
    for section_id, number in keys:
        kind, name = section_id.split("_")
        names.append(f"{kinds[kind]} {name}" + (f"({number})" if number else ""))
    return ", ".join(names)


def _format(passages: list[law.Passage], known: list[law.Passage]) -> str:
    """Write passages for the model. Text it has already read is not sent twice."""
    if not passages:
        return "Nothing found. Try other words."
    texts = []
    for p in passages:
        heading = f"[{p.reference}] {p.title}" + (f" ({p.chapter})" if p.chapter else "")
        texts.append(f"{heading}\n{'(you have already read this)' if p in known else p.text}")
    return "\n\n".join(texts)


def is_malformed_reply(error: Exception) -> bool:
    """Open models sometimes write a reply or tool call that Groq cannot read."""
    if not isinstance(error, BadRequestError) or not isinstance(error.body, dict):
        return False
    return error.body.get("error", {}).get("code") in ("output_parse_failed", "tool_use_failed")


def build_graph(model):
    """Build the graph. The model must already know the tools (see `create_model`)."""

    def call_model(state: State) -> dict:
        today = date.today().strftime("%d %B %Y")
        system = SystemMessage(PROMPT.format(today=today, out_of_scope=OUT_OF_SCOPE))
        return {"messages": [model.invoke([system, *state["messages"]])]}

    def call_tools(state: State) -> dict:
        results, read = [], []
        for call in state["messages"][-1].tool_calls:
            known = state["passages"] + read
            size = sum(len(passage.text) for passage in known)
            if state["tool_rounds"] >= MAX_TOOL_ROUNDS or size >= MAX_READ_CHARS:
                content = "Reading limit reached. Answer now with what you have read."
            elif call["name"] not in TOOLS:
                content = f"There is no tool named {call['name']}."
            else:
                try:
                    found = TOOLS[call["name"]].invoke(call["args"])
                    special = links.linked_to(found, call["args"]["language"])
                    special = [passage for passage in special if passage not in known]
                    content = _format(found, known)
                    if special:
                        content += f"\n\n{SPECIAL_RULES}\n\n{_format(special, known)}"
                    read += [passage for passage in found if passage not in known] + special
                except ValueError as error:  # wrong arguments: let the model correct them
                    content = f"Wrong arguments: {error}"
            results.append(ToolMessage(content, tool_call_id=call["id"]))
        return {"messages": results, "passages": read, "tool_rounds": 1}

    def check_citations(state: State) -> dict:
        problem = find_problem(state["messages"][-1].text, state["passages"])
        update = {"problem": problem, "tries": 1}
        if problem and state["tries"] + 1 < MAX_TRIES:
            update["messages"] = [
                HumanMessage(
                    f"{problem} Correct the citations, read more text if needed, and write the "
                    "full answer again."
                )
            ]
        return update

    def after_model(state: State) -> str:
        return "tools" if state["messages"][-1].tool_calls else "check"

    def after_check(state: State) -> str:
        return END if isinstance(state["messages"][-1], AIMessage) else "model"

    graph = StateGraph(State)
    retry = RetryPolicy(max_attempts=3, retry_on=is_malformed_reply)
    graph.add_node("model", call_model, retry_policy=retry)
    graph.add_node("tools", call_tools)
    graph.add_node("check", check_citations)
    graph.add_edge(START, "model")
    graph.add_conditional_edges("model", after_model, ["tools", "check"])
    graph.add_edge("tools", "model")
    graph.add_conditional_edges("check", after_check, ["model", END])
    return graph.compile()


def create_model():
    """Connect to Groq. The key is read from the GROQ_API_KEY environment variable."""
    from langchain_groq import ChatGroq

    name = os.environ.get("GROQ_MODEL") or DEFAULT_MODEL
    return ChatGroq(model=name, temperature=0, max_retries=5).bind_tools(list(TOOLS.values()))


def ask(question: str, model=None) -> Answer:
    graph = build_graph(model or create_model())
    start = {"messages": [HumanMessage(question)], "passages": [], "tool_rounds": 0, "tries": 0}
    state = graph.invoke(start)
    text = state["messages"][-1].text
    if text.strip() == OUT_OF_SCOPE:
        return Answer(OUT_OF_SCOPE_MESSAGE, [], "")
    sources: dict[str, law.Passage] = {}
    for key in cited_keys(text):
        for passage in state["passages"]:
            if matches(key, passage):
                sources.setdefault(passage.reference, passage)
    return Answer(text, list(sources.values()), state["problem"], state["passages"])
