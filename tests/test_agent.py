"""Checks the search and the agent loop with a scripted model, so no key or network is needed."""

import unittest

import httpx
from groq import BadRequestError
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from aiact import agent, law, search


class ScriptedModel:
    """Stands in for the real model and returns the given messages one by one."""

    def __init__(self, *replies: AIMessage | Exception) -> None:
        self.replies = list(replies)
        self.seen: list[list] = []

    def invoke(self, messages: list) -> AIMessage:
        self.seen.append(messages)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


def call(name: str, **args) -> AIMessage:
    return AIMessage("", tool_calls=[{"name": name, "args": args, "id": f"call_{name}"}])


class TestReferences(unittest.TestCase):
    def test_find_references(self):
        cases = {
            "Article 5(1)(f)": [("art_5", "1")],
            "Article 113(c)": [("art_113", "c")],
            "Article 5(1a)": [("art_5", "1a")],
            "article 5(1 bis)": [("art_5", "1a")],
            "Article 4 bis(1)": [("art_4a", "1")],
            "Article premier(2)": [("art_1", "2")],
            "Annex III, point 4(a)": [("anx_III", "4")],
            "Annexe III, point 4": [("anx_III", "4")],
            "Annex III(4)": [("anx_III", "4")],
            "Article 6(2) and Annex III": [("art_6", "2"), ("anx_III", "")],
            "no reference here": [],
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(law.find_references(text), expected)

    def test_every_passage_reference_can_be_read_back(self):
        for language in law.LANGUAGES:
            for section in law.load(language):
                for passage in section.passages:
                    with self.subTest(language=language, reference=passage.reference):
                        self.assertEqual(passage.key[0], section.section_id)


class TestCitations(unittest.TestCase):
    def test_find_problem(self):
        read = [p for s in law.load("en") if s.label in ("Article 5", "Article 113") for p in s.passages]
        good = ["[Article 5]", "[Article 5(1)(f)]", "[Article 113(c)]", "【Article 5(1)】"]
        bad = ["Article 5(1)", "[Article 5(f)]", "[Article 5(9)]", "[Article 6(1)]"]
        for text in good:
            with self.subTest(text=text):
                self.assertEqual(agent.find_problem(text, read), "")
        for text in bad:
            with self.subTest(text=text):
                self.assertNotEqual(agent.find_problem(text, read), "")


class TestSearch(unittest.TestCase):
    def test_expected_article_is_in_the_results(self):
        cases = [
            ("en", "emotion recognition workplace education prohibited", "art_5"),
            ("en", "AI systems for recruitment and selection of candidates", "anx_III"),
            ("en", "AI literacy of staff", "art_4"),
            ("en", "transparency chatbot interacting directly with natural persons", "art_50"),
            ("en", "administrative fines worldwide annual turnover", "art_99"),
            ("fr", "maîtrise de l'IA par le personnel", "art_4"),
            ("fr", "reconnaissance des émotions sur le lieu de travail", "art_5"),
        ]
        for language, query, expected in cases:
            with self.subTest(query=query):
                found = [passage.section_id for passage in search.index(language).search(query)]
                self.assertIn(expected, found)

    def test_unknown_words_find_nothing(self):
        self.assertEqual(search.index("en").search("zzzz"), [])


class TestAgent(unittest.TestCase):
    def test_answer_with_a_checked_citation(self):
        model = ScriptedModel(
            call("read_section", reference="Article 4", language="en"),
            AIMessage("Yes, you must support AI literacy [Article 4(1)]."),
        )
        answer = agent.ask("Do I need to train my staff?", model)
        self.assertEqual(answer.problem, "")
        self.assertEqual([source.reference for source in answer.sources], ["Article 4(1)"])

    def test_unread_citation_gets_one_more_try(self):
        model = ScriptedModel(
            AIMessage("Yes [Article 4]."),
            call("read_section", reference="Article 4", language="en"),
            AIMessage("Yes [Article 4]."),
        )
        answer = agent.ask("Do I need to train my staff?", model)
        self.assertEqual(answer.problem, "")
        self.assertIsInstance(model.seen[1][-1], HumanMessage)
        self.assertIn("Article 4", model.seen[1][-1].content)

    def test_warning_when_the_second_try_also_fails(self):
        model = ScriptedModel(AIMessage("Yes."), AIMessage("Yes [Article 999]."))
        answer = agent.ask("Do I need to train my staff?", model)
        self.assertIn("Article 999", answer.problem)
        self.assertEqual(answer.sources, [])

    def test_wrong_arguments_are_sent_back_to_the_model(self):
        model = ScriptedModel(
            call("search_law", query="literacy", language="de"),
            call("search_law", query="AI literacy", language="en"),
            AIMessage("Yes [Article 4(1)]."),
        )
        answer = agent.ask("Do I need to train my staff?", model)
        self.assertEqual(answer.problem, "")
        self.assertIn("Wrong arguments", model.seen[1][-1].content)

    def test_the_number_of_searches_is_limited(self):
        searches = [
            call("search_law", query="literacy", language="en")
            for _ in range(agent.MAX_TOOL_ROUNDS + 1)
        ]
        model = ScriptedModel(*searches, AIMessage("Yes [Article 4(1)]."))
        agent.ask("Do I need to train my staff?", model)
        last = model.seen[-1][-1]
        self.assertIsInstance(last, ToolMessage)
        self.assertIn("limit reached", last.content)

    def test_malformed_reply_is_tried_again(self):
        response = httpx.Response(400, request=httpx.Request("POST", "http://localhost"))
        body = {"error": {"code": "output_parse_failed"}}
        model = ScriptedModel(
            BadRequestError("Parsing failed", response=response, body=body),
            call("read_section", reference="Article 4", language="en"),
            AIMessage("Yes [Article 4(1)]."),
        )
        self.assertEqual(agent.ask("Do I need to train my staff?", model).problem, "")

    def test_other_errors_are_not_hidden(self):
        response = httpx.Response(400, request=httpx.Request("POST", "http://localhost"))
        error = BadRequestError("Unknown model", response=response, body={"error": {"code": "x"}})
        with self.assertRaises(BadRequestError):
            agent.ask("Do I need to train my staff?", ScriptedModel(error))

    def test_off_topic_question_stops_at_once(self):
        model = ScriptedModel(AIMessage(agent.OUT_OF_SCOPE))
        answer = agent.ask("What is the best pizza in Dublin?", model)
        self.assertEqual(answer, agent.Answer(agent.OUT_OF_SCOPE_MESSAGE, [], ""))

    def test_special_rules_come_with_the_text_that_they_change(self):
        model = ScriptedModel(
            call("read_section", reference="Article 99(3)", language="en"),
            call("read_section", reference="Article 99(4)", language="en"),
            AIMessage("The lower amount [Article 99(6)]."),
        )
        answer = agent.ask("What is the maximum fine for a start-up?", model)
        self.assertEqual(answer.problem, "")
        first, second = (seen[-1].content for seen in model.seen[1:3])
        self.assertIn("(Chapter XII)", first)
        self.assertLess(first.index(agent.SPECIAL_RULES), first.index("[Article 99(6)]"))
        # The second article has the same special rule, and a new one for small mid-caps.
        self.assertNotIn("[Article 99(6)]", second)
        self.assertIn("[Article 99(6a)]", second)

    def test_the_same_text_is_not_sent_twice(self):
        model = ScriptedModel(
            call("read_section", reference="Article 4", language="en"),
            call("read_section", reference="Article 4", language="en"),
            AIMessage("Yes [Article 4(1)]."),
        )
        agent.ask("Do I need to train my staff?", model)
        self.assertIn("AI literacy of their staff", model.seen[1][-1].content)
        self.assertNotIn("AI literacy of their staff", model.seen[2][-1].content)


if __name__ == "__main__":
    unittest.main()
