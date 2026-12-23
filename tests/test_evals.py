"""Checks the test questions and the scoring, without a key or network."""

import re
import unittest

from aiact import law
from evals import run


class TestQuestions(unittest.TestCase):
    def test_questions_are_valid(self):
        questions = run.load_questions()
        self.assertEqual(len({question["id"] for question in questions}), len(questions))
        for question in questions:
            with self.subTest(question=question["id"]):
                self.assertIn(question["language"], law.LANGUAGES)
                self.assertIn(question.get("set", "first"), run.SETS)
                self.assertTrue(question["facts"])
                for pattern in question["facts"].values():
                    re.compile(pattern)
                if question["cite"]:
                    key = law.find_references(question["cite"])[0]
                    keys = {p.key for s in law.load("en") for p in s.passages}
                    self.assertIn(key, keys)


class TestScore(unittest.TestCase):
    question = {"cite": "Article 5(1)", "facts": {"it is prohibited": "prohibit"}}

    def result(self, answer, read=("Article 5(1)",), problem=""):
        return {"answer": answer, "read": list(read), "problem": problem}

    def test_good_answer(self):
        scores = run.score(self.question, self.result("Prohibited [Article 5(1)(f)]."))
        self.assertEqual(scores, {"read": True, "cited": True, "facts": True, "valid": True})

    def test_bad_answer(self):
        result = self.result("Allowed [Article 6(1)].", read=["Article 6(1)"], problem="wrong")
        self.assertEqual(set(run.score(self.question, result).values()), {False})

    def test_article_without_numbered_paragraphs(self):
        question = {"cite": "Article 113", "facts": {}}
        result = self.result("From 2027 [Article 113(c)(i)].", read=["Article 113"])
        self.assertTrue(run.score(question, result)["cited"])

    def test_typographic_characters_do_not_matter(self):
        question = {"facts": {"high-risk": "high-risk", "date": "2 december 2027"}}
        text = "It is high\u2011risk from 2\u00a0December\u202f2027."
        self.assertEqual(run.missing_facts(question, text), [])


if __name__ == "__main__":
    unittest.main()
