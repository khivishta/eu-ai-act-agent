"""Checks the judge's scale and the comparison with a person, without a key or network."""

import unittest

from evals import judge, run


class TestJudge(unittest.TestCase):
    def test_every_score_has_a_verdict(self):
        cases = {0: "wrong", 3: "wrong", 4: "incomplete", 7: "incomplete", 8: "right", 10: "right"}
        for score, expected in cases.items():
            with self.subTest(score=score):
                self.assertEqual(judge.verdict(score), expected)

    def test_the_judge_gets_the_expected_article_and_the_cited_ones(self):
        question = next(q for q in run.load_questions() if q["id"] == "fine_startup")
        texts = judge.law_text(question, "35 000 000 EUR [Article 99(3)]")
        self.assertTrue(texts[0].startswith("[Article 99(6)]"))
        self.assertTrue(texts[1].startswith("[Article 99(3)]"))

    def test_question_without_an_article(self):
        question = next(q for q in run.load_questions() if q["id"] == "off_topic")
        self.assertEqual(len(judge.law_text(question, "No.")), 1)

    def test_agreement(self):
        human = {"a": "right", "b": "right", "c": "wrong", "d": "wrong", "e": "unsure"}
        self.assertEqual(judge.agreement(human, dict(human)), (4, 4, 1.0))
        # A judge that always says "right" agrees half of the time here, but only by chance.
        always_right = dict.fromkeys(human, "right")
        self.assertEqual(judge.agreement(human, always_right), (2, 4, 0.0))
        self.assertEqual(judge.agreement({}, {}), (0, 0, 0.0))


if __name__ == "__main__":
    unittest.main()
