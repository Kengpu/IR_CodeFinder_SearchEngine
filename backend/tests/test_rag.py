from __future__ import annotations

import unittest
from unittest import mock

import httpx
from fastapi.testclient import TestClient

from app.main import create_app
from app.services.llm import LLMConfig, LLMError, LLMResponse, create_llm_client
from app.services.rag import normalize_citations
from tests.test_api import fixture_pipeline


class FakeLLM:
    def __init__(self, reply="", error=None):
        self.reply, self.error, self.messages = reply, error, None

    async def generate(self, messages, **kwargs):
        self.messages = messages
        if self.error:
            raise self.error
        return LLMResponse(content=self.reply, model="fake", provider="fake")


class CitationTests(unittest.TestCase):
    def test_formats_are_unified_and_unknown_numbers_dropped(self):
        text, cited = normalize_citations("Cause [Source 2]. Fix [1, 9]. Bad [7].", 3)
        self.assertEqual(text, "Cause [2]. Fix [1]. Bad .")
        self.assertEqual(cited, [2, 1])

    def test_code_is_not_a_citation(self):
        source = "Use `items[1]` here [2].\n```\nx = items[1]\n```"
        self.assertEqual(normalize_citations(source, 2), (source, [2]))


class AnswerEndpointTests(unittest.TestCase):
    def ask(self, llm, **params):
        app = create_app(fixture_pipeline())
        app.state.llm_client = llm
        return TestClient(app).get("/answer", params={"q": "Python TypeError operand"} | params)

    def test_answer_is_grounded_in_retrieved_documents(self):
        llm = FakeLLM("You add a string to a number. Convert it first [1].")
        response = self.ask(llm)
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertIn("[1]", body["answer"])
        self.assertEqual((body["sources"][0]["doc_id"], body["sources"][0]["cited"]), ("so-1001", True))
        self.assertFalse(any(source["cited"] for source in body["sources"][1:]))
        prompt = llm.messages[1].content
        self.assertIn("Convert the string to an integer", prompt)
        self.assertIn("Python TypeError operand", prompt)

    def test_filters_limit_the_sources(self):
        body = self.ask(FakeLLM("Check the import [1]."), language="javascript").json()
        self.assertEqual([source["doc_id"] for source in body["sources"]], ["so-1002"])

    def test_unanswerable_question_returns_no_answer(self):
        body = self.ask(FakeLLM("NO_ANSWER")).json()
        self.assertIsNone(body["answer"])
        self.assertTrue(body["sources"])

    def test_no_documents_means_the_llm_is_not_called(self):
        llm = FakeLLM("anything")
        self.assertEqual(self.ask(llm, language="cobol").json()["sources"], [])
        self.assertIsNone(llm.messages)

    def test_failures_do_not_leak_provider_details(self):
        for error, status in ((LLMError("gemini request failed (429): project 123"), 502),
                              (LLMError("gemini request failed (400): key abc"), 502),
                              (httpx.ConnectError("refused"), 503),
                              (httpx.ReadTimeout("slow"), 504)):
            response = self.ask(FakeLLM(error=error))
            self.assertEqual(response.status_code, status)
            self.assertNotIn("123", response.text)
            self.assertNotIn("abc", response.text)
        self.assertEqual(self.ask(FakeLLM("")).status_code, 502)
        self.assertEqual(self.ask(FakeLLM("x"), q="  ").status_code, 422)

    def test_busy_provider_is_retried_once(self):
        class BusyLLM(FakeLLM):
            def __init__(self, failures):
                super().__init__("Convert it [1].")
                self.failures, self.calls = failures, 0

            async def generate(self, messages, **kwargs):
                self.calls += 1
                if self.calls <= self.failures:
                    raise LLMError("gemini request failed (503): high demand")
                return await super().generate(messages)

        with mock.patch("app.services.rag.BUSY_RETRY_SECONDS", 0):
            self.assertEqual(self.ask(BusyLLM(1)).status_code, 200)
            busy = BusyLLM(9)
            response = self.ask(busy)
        self.assertEqual((response.status_code, busy.calls), (502, 2))
        self.assertIn("busy", response.json()["detail"])

    def test_real_gemini_client_against_a_stub_server(self):
        seen = []

        def handler(request):
            seen.append(request)
            return httpx.Response(200, json={"candidates": [{"content": {"parts": [
                {"text": "Convert the value [1]."}]}}]})

        client = create_llm_client(LLMConfig(provider="gemini", model="m", api_key="k", base_url=""),
                                   transport=httpx.MockTransport(handler))
        self.assertEqual(self.ask(client).json()["answer"], "Convert the value [1].")
        self.assertIn("using only the numbered sources", seen[0].content.decode())


if __name__ == "__main__":
    unittest.main()
