"""Turn the official EU AI Act files into short passages with exact references.

Source: consolidated text of Regulation (EU) 2024/1689, version of 27 July 2026,
which includes the changes made by Regulation (EU) 2026/1744.
"""

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from functools import cached_property, lru_cache
from pathlib import Path

SOURCE_DIR = Path(__file__).resolve().parent.parent / "data" / "source"
LANGUAGES = ("en", "fr")
MAX_PASSAGE_CHARS = 1500

XHTML = "{http://www.w3.org/1999/xhtml}"
AMENDING_ACT = "32026R1744"

# French numbers inserted text with Latin words: "Article 4 bis" is "Article 4a" in English.
LATIN = {"bis": "a", "ter": "b", "quater": "c", "quinquies": "d", "sexies": "e"}
REFERENCE = re.compile(
    r"""
    \b articles? \s+ (?P<number> \d+ | premier) (?P<letter> [a-z]\b | \s(?:bis|ter|quater|quinquies)\b)?
       (?: \s? \( (?P<paragraph> \d+ (?: \s?[a-z]+ )? | [a-z]{1,2} ) \) )?
    |
    \b annexe? \s+ (?P<annex> [IVX]+ ) \b
       (?: ,? \s* points? \s+ (?P<point> \d+ | \(?[a-z]\) ) | \s? \( (?P<bracket> \d+ | [a-z] ) \) )?
    """,
    re.IGNORECASE | re.VERBOSE,
)


def _number(text: str | None) -> str:
    """Write a paragraph or article suffix the English way: "1 bis" becomes "1a"."""
    return "".join(LATIN.get(word, word) for word in (text or "").lower().split())


def find_references(text: str) -> list[tuple[str, str]]:
    """Find mentions such as "Article 5(1)(a)" and return keys such as ("art_5", "1").

    The second value is the first paragraph or point given, or empty if there is none.
    """
    keys = []
    for match in REFERENCE.finditer(text):
        if match["annex"]:
            point = match["point"] or match["bracket"] or ""
            keys.append((f"anx_{match['annex'].upper()}", point.strip("()").lower()))
        else:
            number = match["number"].lower().replace("premier", "1")
            section_id = f"art_{number}{_number(match['letter'])}"
            keys.append((section_id, _number(match["paragraph"])))
    return keys


@dataclass(frozen=True)
class Passage:
    """A piece of one article or annex, small enough to give to a model."""

    section_id: str  # "art_5" or "anx_III"
    reference: str  # "Article 5(1)"
    chapter: str  # "Chapter III, Section 1", or empty for an annex
    title: str
    text: str
    amended: bool  # True if Regulation (EU) 2026/1744 changed this text

    @cached_property
    def key(self) -> tuple[str, str]:
        """The same kind of key that `find_references` returns."""
        return find_references(self.reference)[0]


@dataclass(frozen=True)
class Section:
    """One full article or annex."""

    section_id: str
    label: str  # "Article 5"
    title: str
    passages: tuple[Passage, ...]


@dataclass
class _Line:
    text: str
    paragraph: str | None  # "1" for the first numbered paragraph, if any
    amended: bool


def _classes(node: ET.Element) -> set[str]:
    return set(node.get("class", "").split())


def _clean(text: str) -> str:
    text = re.sub(r"[►▼◄]\s*(?:[BMC]\d*)?", " ", text)
    text = re.sub(r"\(\s*\)", " ", text)  # what is left of a removed footnote number
    text = re.sub(r"\s+", " ", text).strip()
    return re.sub(r"\s+([,.)])", r"\1", text)


def _inline_text(node: ET.Element) -> str:
    """Text of a node without footnote numbers. Powers are written as 10^25."""
    if node.tag == f"{XHTML}a" and node.get("href", "").startswith("#E"):
        return ""
    parts = [node.text or ""]
    for child in node:
        parts += [_inline_text(child), child.tail or ""]
    text = "".join(parts)
    if "superscript" in _classes(node) and text.strip().isdigit():
        return f"^{text.strip()}"
    return text


class _Reader:
    """Walks the document in order and remembers which act wrote the current text."""

    BLOCKS = {f"{XHTML}{tag}" for tag in ("div", "p", "table")}
    TITLES = {"title-article-norm", "eli-title", "title-annex-1", "title-annex-2"}

    def __init__(self) -> None:
        self.in_amendment = False

    def read(self, node: ET.Element, points_are_paragraphs: bool = False) -> list[_Line]:
        self.lines: list[_Line] = []
        self.paragraph: str | None = None
        self.points_are_paragraphs = points_are_paragraphs
        self._walk(node, marker="", depth=0)
        return self.lines

    def note_change(self, node: ET.Element) -> None:
        """Read a marker such as "▼M1", which says which act wrote the text after it."""
        link = node.find(f"{XHTML}a")
        self.in_amendment = link is not None and AMENDING_ACT in link.get("href", "")

    def _add(self, text: str, marker: str, depth: int) -> str:
        """Store one line. Returns the marker if there was no text to attach it to."""
        text = _clean(text)
        if not text:
            return marker
        line = "  " * depth + (f"{marker} {text}" if marker else text)
        self.lines.append(_Line(line, self.paragraph, self.in_amendment))
        return ""

    def _walk(self, node: ET.Element, marker: str, depth: int) -> str:
        loose = node.text or ""  # text that sits directly in this node
        for child in node:
            classes = _classes(child)
            if child.tag not in self.BLOCKS:
                if "no-parag" in classes:
                    marker = _clean(_inline_text(child))
                    if depth == 0:
                        # A quoted number such as "‘3." is part of another law.
                        self.paragraph = marker.rstrip(".)") if marker[:1].isdigit() else None
                else:
                    loose += _inline_text(child)
                loose += child.tail or ""
                continue

            marker = self._add(loose, marker, depth)
            loose = child.tail or ""
            if "modref" in classes:
                self.note_change(child)
            elif classes & self.TITLES:
                continue
            elif "grid-list" in classes:
                label, body = list(child)[:2]
                point = _clean(_inline_text(label))
                if depth == 0 and self.points_are_paragraphs:
                    self.paragraph = point.rstrip(".") if re.search(r"\w", point) else None
                self._walk(body, f"{marker} {point}".strip(), depth + 1)
                marker = ""
            elif child.tag == f"{XHTML}table":
                for row in child.iter(f"{XHTML}tr"):
                    cells = [_clean(_inline_text(cell)) for cell in row]
                    marker = self._add(" | ".join(filter(None, cells)), marker, depth)
            elif child.tag == f"{XHTML}p":
                marker = self._add(_inline_text(child), marker, depth)
            else:
                marker = self._walk(child, marker, depth)
        return self._add(loose, marker, depth)


def _split(
    lines: list[_Line], section_id: str, label: str, chapter: str, title: str
) -> list[Passage]:
    """Group lines by numbered paragraph, and cut long paragraphs at a line break."""
    passages: list[Passage] = []
    group: list[_Line] = []

    def close() -> None:
        if not group:
            return
        number = group[0].paragraph
        if number is None:
            reference = label
        elif section_id.startswith("art_"):
            reference = f"{label}({number})"
        else:
            reference = f"{label}, point {number}"
        text = "\n".join(line.text for line in group)
        amended = any(line.amended for line in group)
        passages.append(Passage(section_id, reference, chapter, title, text, amended))
        group.clear()

    for line in lines:
        size = sum(len(item.text) + 1 for item in group) + len(line.text)
        if group and (line.paragraph != group[0].paragraph or size > MAX_PASSAGE_CHARS):
            close()
        group.append(line)
    close()
    return passages


def _headings(node: ET.Element, *names: str) -> list[str]:
    return [_clean(_inline_text(item)) for item in node.iter() if _classes(item) & set(names)]


def _read_section(node: ET.Element, reader: _Reader, chapter: str) -> Section:
    section_id = node.get("id", "")
    if section_id.startswith("art_"):
        label = _headings(node, "title-article-norm")[0]
        title = _headings(node, "stitle-article-norm")[0]
        lines = reader.read(node)
    else:
        # Point numbers are only unique in annexes that are not divided into sections.
        divided = bool(_headings(node, "title-gr-seq-level-1"))
        lines = reader.read(node, points_are_paragraphs=not divided)
        first, *rest = _headings(node, "title-annex-1", "title-annex-2")
        label = first.replace("ANNEXE", "Annexe").replace("ANNEX ", "Annex ")
        title = " ".join(rest) or lines[0].text
    passages = _split(lines, section_id, label, chapter, title)
    return Section(section_id, label, title, tuple(passages))


def _chapter(node: ET.Element, parent: str) -> str:
    """Name of a chapter or of a section in it. Article 113 sets dates by chapter and section."""
    if not re.fullmatch(r"cpt_[IVX]+(\.sct_\d+)?", node.get("id", "")):
        return parent
    heading = next(child for child in node if "title-division-1" in _classes(child))
    word, number = _clean(_inline_text(heading)).split()
    return f"{parent}, {word.capitalize()} {number}".lstrip(", ")


def parse(xhtml: str) -> list[Section]:
    """Read every article and annex, in the order of the law."""
    reader = _Reader()
    sections: list[Section] = []

    def visit(node: ET.Element, chapter: str) -> None:
        for child in node:
            if re.fullmatch(r"art_\d+[a-z]?|anx_[IVX]+", child.get("id", "")):
                sections.append(_read_section(child, reader, chapter))
            elif "modref" in _classes(child):
                reader.note_change(child)
            else:
                visit(child, _chapter(child, chapter))

    visit(ET.fromstring(xhtml.lstrip()), "")
    return sections


@lru_cache
def load(language: str) -> tuple[Section, ...]:
    """Load the law in English ("en") or French ("fr")."""
    if language not in LANGUAGES:
        raise ValueError(f"language must be one of {LANGUAGES}, not {language!r}")
    source = SOURCE_DIR / f"ai_act_{language}.xhtml"
    return tuple(parse(source.read_text(encoding="utf-8")))
