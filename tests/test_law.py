"""Checks that the law is read completely and that references point to the right text."""

import re
import unittest
import xml.etree.ElementTree as ET
from collections import Counter

from aiact import law


def words_in_source(node: ET.Element) -> Counter:
    """Count the words of a section in a second, simpler way than law.py does."""
    html = ET.tostring(node, encoding="unicode")
    html = re.sub(r'(?s)<(\w+:)?p class="modref">.*?</(\w+:)?p>', " ", html)
    html = re.sub(r'(?s)<(\w+:)?a href="#E.*?</(\w+:)?a>', " ", html)
    html = re.sub(r'<(\w+:)?span class="(superscript|italics|boldface)">', "", html)
    text = re.sub(r"<[^>]+>", " ", html)
    return Counter(re.findall(r"\w", re.sub(r"[►▼◄]\s*(?:[BMC]\d*)?", " ", text)))


class TestLaw(unittest.TestCase):
    def test_both_languages_have_the_same_sections(self):
        english = [section.section_id for section in law.load("en")]
        french = [section.section_id for section in law.load("fr")]
        self.assertEqual(english, french)
        self.assertEqual(sum(item.startswith("art_") for item in english), 119)
        self.assertEqual(sum(item.startswith("anx_") for item in english), 14)

    def test_no_text_is_lost(self):
        for language in law.LANGUAGES:
            source = (law.SOURCE_DIR / f"ai_act_{language}.xhtml").read_text(encoding="utf-8")
            nodes = {node.get("id"): node for node in ET.fromstring(source.lstrip()).iter()}
            for section in law.load(language):
                with self.subTest(language=language, section=section.label):
                    text = "".join(passage.text for passage in section.passages)
                    title = section.title if section.title != section.passages[0].text else ""
                    if section.passages[0].text.startswith(section.title):
                        title = ""
                    found = Counter(re.findall(r"\w", section.label + title + text))
                    expected = words_in_source(nodes[section.section_id])
                    # "ANNEX III" is written "Annex III" in labels
                    if section.section_id.startswith("anx_"):
                        found, expected = (
                            Counter("".join(c.elements()).lower()) for c in (found, expected)
                        )
                    self.assertEqual(found, expected)

    def test_every_section_has_a_title_and_text(self):
        for language in law.LANGUAGES:
            for section in law.load(language):
                with self.subTest(language=language, section=section.label):
                    self.assertTrue(section.title)
                    self.assertTrue(section.passages)

    def test_the_july_2026_changes_are_included(self):
        sections = {section.section_id: section for section in law.load("en")}
        dates = sections["art_113"].passages[0]
        self.assertIn("2 December 2027", dates.text)
        self.assertIn("2 August 2028", dates.text)
        self.assertTrue(dates.amended)
        self.assertTrue(all(passage.amended for passage in sections["art_4a"].passages))
        self.assertFalse(any(passage.amended for passage in sections["art_3"].passages[:1]))

    def test_powers_of_ten_are_kept(self):
        sections = {section.section_id: section for section in law.load("en")}
        self.assertIn("10^25", " ".join(passage.text for passage in sections["art_51"].passages))

    def test_chapters(self):
        expected = {
            "art_5": ("Chapter II", "Chapitre II"),
            "art_6": ("Chapter III, Section 1", "Chapitre III, Section 1"),
            "art_50": ("Chapter IV", "Chapitre IV"),
            "art_113": ("Chapter XIII", "Chapitre XIII"),
            "anx_III": ("", ""),
        }
        for position, language in enumerate(law.LANGUAGES):
            for section in law.load(language):
                chapters = {passage.chapter for passage in section.passages}
                with self.subTest(language=language, section=section.label):
                    self.assertEqual(len(chapters), 1)
                    self.assertEqual(chapters == {""}, section.section_id.startswith("anx_"))
                    if section.section_id in expected:
                        self.assertEqual(chapters, {expected[section.section_id][position]})

    def test_references(self):
        references = {p.reference for s in law.load("en") for p in s.passages}
        self.assertIn("Article 5(1)", references)
        self.assertIn("Annex III, point 4", references)
        french = {p.reference for s in law.load("fr") for p in s.passages}
        self.assertIn("Article 4 bis(1)", french)


if __name__ == "__main__":
    unittest.main()
