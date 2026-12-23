"""Link each rule to the special rules that limit or change it.

The law often puts an exception in another paragraph or article. Article 99(3) sets a fine, and
Article 99(6) says that start-ups pay the lower amount. The special rule names the rule that it
changes ("paragraphs 3, 4 and 5"), so the links are read from the text by code, without a model.
"""

import re
from functools import lru_cache

from aiact import law

Key = tuple[str, str]  # as returned by `law.find_references`

# Words that announce a special rule. The English text is enough: articles and paragraphs have
# the same numbers in French, so the links are the same.
SIGNAL = re.compile(
    r"""
    \b by \s (?:way \s of \s)? derogation \b | \b notwithstanding \b
    | \b shall \s not \s apply \b | \b shall \s apply \s only \b
    | ^ \W* (?:\d+[a-z]?\.\s)? in \s the \s case \s of \b
    | ^ \W* (?:\d+[a-z]?\.\s)? for \s the \s purposes \s of \s paragraph \b
    """,
    re.IGNORECASE | re.VERBOSE,
)
# Rules for systems that were on the market before a date also change Article 113, which has
# the general dates.
TRANSITION = re.compile(r"placed on the market[^.]{0,60} before", re.IGNORECASE)
DATES = ("art_113", "")

# References that a special rule mentions but does not change.
NOT_CHANGED = re.compile(
    r"""
    without \s prejudice \s to \s the \s application \s of \s Article \s \d+
    | as \s defined \s in \s Article \s \d+
    | Articles? \s [^.;]{0,40}? \s of \s (?:\w+\s)? (?:Regulation|Directive|Decision) \s \((?:EU|EC)
    """,
    re.IGNORECASE | re.VERBOSE,
)
PARAGRAPHS = re.compile(r"\bparagraphs? (\d+[a-z]?(?:(?:, | and | or | to )\d+[a-z]?)*)")


def _targets(sentence: str, section_id: str) -> list[Key]:
    """Rules named in a sentence. "Paragraph 2" means paragraph 2 of the same article."""
    sentence = NOT_CHANGED.sub(" ", sentence)
    keys = law.find_references(sentence)
    for match in PARAGRAPHS.finditer(sentence):
        numbers = re.findall(r"\d+[a-z]?", match[1])
        if " to " in match[1] and all(number.isdigit() for number in numbers):
            numbers = [str(n) for n in range(int(numbers[0]), int(numbers[-1]) + 1)]
        keys += [(section_id, number) for number in numbers]
    return keys


@lru_cache
def special_rules() -> dict[Key, tuple[Key, ...]]:
    """For each rule, the keys of the passages that limit or change it."""
    articles = [section for section in law.load("en") if section.section_id.startswith("art_")]
    existing = {passage.key for section in law.load("en") for passage in section.passages}
    links: dict[Key, dict[Key, None]] = {}
    for passage in (passage for section in articles for passage in section.passages):
        targets: list[Key] = []
        for sentence in re.split(r"(?<=[.;:])\s+(?=[A-Z])|\n", passage.text):
            if SIGNAL.search(sentence) or TRANSITION.search(sentence):
                targets += _targets(sentence, passage.section_id)
            if TRANSITION.search(sentence):
                targets.append(DATES)
        for key in targets:
            # "Article 113(3)" is stored as Article 113, which has no numbered paragraphs.
            key = key if key in existing else (key[0], "")
            if key != passage.key:
                links.setdefault(key, {})[passage.key] = None
    return {key: tuple(found) for key, found in links.items()}


def linked_to(passages: list[law.Passage], language: str) -> list[law.Passage]:
    """Special rules for these passages, without the passages themselves."""
    wanted: dict[Key, None] = {}
    for passage in passages:
        for key in (passage.key, (passage.section_id, "")):
            wanted.update(dict.fromkeys(special_rules().get(key, ())))
    every = [passage for section in law.load(language) for passage in section.passages]
    return [p for key in wanted for p in every if p.key == key and p not in passages]
