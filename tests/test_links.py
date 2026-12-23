"""Checks the links between rules and their exceptions."""

import unittest

from aiact import law, links


class TestLinks(unittest.TestCase):
    def test_known_exceptions_are_linked(self):
        cases = [
            (("art_99", "3"), ("art_99", "6")),  # lower fines for small companies
            (("art_99", "5"), ("art_99", "6a")),  # and for small mid-caps
            (("art_6", "2"), ("art_6", "3")),  # systems in Annex III that are not high-risk
            (("anx_III", ""), ("art_6", "3")),
            (("art_50", "2"), ("art_111", "4")),  # later date for systems already on the market
            (("art_113", ""), ("art_111", "2")),
            (("art_73", "2"), ("art_73", "3")),  # shorter time to report some incidents
            (("art_53", "1"), ("art_53", "2")),  # open-source models
        ]
        for rule, special in cases:
            with self.subTest(rule=rule):
                self.assertIn(special, links.special_rules()[rule])

    def test_references_that_are_not_changed_are_ignored(self):
        rules = links.special_rules()
        self.assertNotIn(("art_3", ""), rules)  # only named for its definitions
        self.assertNotIn(("art_5", ""), rules)  # named as "without prejudice to Article 5"

    def test_links_point_to_existing_text(self):
        for language in law.LANGUAGES:
            passages = [passage for section in law.load(language) for passage in section.passages]
            keys = {p.key for p in passages}
            sections = {p.section_id for p in passages}
            for rule, special in links.special_rules().items():
                with self.subTest(language=language, rule=rule):
                    self.assertTrue(rule in keys or (rule[1] == "" and rule[0] in sections))
                    self.assertTrue(keys.issuperset(special))

    def test_links_work_in_french(self):
        article = [p for s in law.load("fr") for p in s.passages if p.key == ("art_99", "3")]
        found = links.linked_to(article, "fr")
        self.assertEqual([passage.reference for passage in found], ["Article 99(6)"])
        self.assertIn("jeunes pousses", found[0].text)  # start-ups

    def test_text_is_not_linked_to_itself(self):
        article = [p for s in law.load("en") for p in s.passages if p.section_id == "art_99"]
        self.assertEqual(links.linked_to(article, "en"), [])


if __name__ == "__main__":
    unittest.main()
