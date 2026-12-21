from __future__ import annotations

import asyncio
import json
import unittest

import httpx

from app.services.llm import (
    GeminiClient,
    LLMConfig,
    LLMConfigurationError,
    LLMError,
    LLMMessage,
    OllamaClient,
    OpenAICompatibleClient,
    create_llm_client,
)


def _run(coro):
    return asyncio.run(coro)


class LLMClientFactoryTests(unittest.TestCase):
    def test_creates_supported_providers(self):
        self.assertIsInstance(
            create_llm_client(LLMConfig(provider="ollama", model="qwen2.5-coder:7b")),
            OllamaClient,
        )
        self.assertIsInstance(
            create_llm_client(LLMConfig(provider="openai", model="gpt-4o-mini", api_key="sk-test")),
            OpenAICompatibleClient,
        )
        self.assertIsInstance(
            create_llm_client(
                LLMConfig(provider="vllm", model="qwen2.5-coder", base_url="http://localhost:8000/v1")
            ),
            OpenAICompatibleClient,
        )
        self.assertIsInstance(
            create_llm_client(LLMConfig(provider="gemini", model="gemini-2.5-flash", api_key="gem-key")),
            GeminiClient,
        )

    def test_rejects_unknown_provider_or_empty_model(self):
        with self.assertRaises(LLMConfigurationError):
            create_llm_client(LLMConfig(provider="unknown", model="m"))
        with self.assertRaises(LLMConfigurationError):
            create_llm_client(LLMConfig(provider="ollama", model="   "))

    def test_requires_api_key_for_cloud_providers(self):
        with self.assertRaises(LLMConfigurationError):
            create_llm_client(LLMConfig(provider="openai", model="gpt-4o-mini", api_key="", base_url=""))
        with self.assertRaises(LLMConfigurationError):
            create_llm_client(LLMConfig(provider="gemini", model="gemini-2.5-flash", api_key=""))


class OllamaClientTests(unittest.TestCase):
    def test_generate_and_stream(self):
        captured: list[dict] = []

        def handler(request: httpx.Request) -> httpx.Response:
            body = json.loads(request.content.decode("utf-8"))
            captured.append(body)
            if not body["stream"]:
                return httpx.Response(
                    200,
                    json={
                        "model": "qwen2.5-coder:7b",
                        "message": {"role": "assistant", "content": "Use int(x)."},
                        "prompt_eval_count": 12,
                        "eval_count": 5,
                    },
                )
            lines = (
                json.dumps({"message": {"content": "Use "}}) + "\n"
                + json.dumps({"message": {"content": "int(x)."}}) + "\n"
            )
            return httpx.Response(200, content=lines.encode("utf-8"))

        client = create_llm_client(
            LLMConfig(provider="ollama", model="qwen2.5-coder:7b"),
            transport=httpx.MockTransport(handler),
        )
        messages = [LLMMessage(role="user", content="Fix TypeError")]

        resp = _run(client.generate(messages))
        self.assertEqual(resp.content, "Use int(x).")
        self.assertEqual(resp.provider, "ollama")
        self.assertEqual(resp.usage, {"prompt_tokens": 12, "completion_tokens": 5})

        async def collect_stream():
            return [chunk async for chunk in client.stream(messages)]

        chunks = _run(collect_stream())
        self.assertEqual(chunks, ["Use ", "int(x)."])
        self.assertEqual(len(captured), 2)


class OpenAICompatibleClientTests(unittest.TestCase):
    def test_generate_stream_and_error(self):
        def handler(request: httpx.Request) -> httpx.Response:
            self.assertEqual(request.headers.get("authorization"), "Bearer sk-test")
            body = json.loads(request.content.decode("utf-8"))
            if body["model"] == "bad-model":
                return httpx.Response(404, text="model not found")
            if not body["stream"]:
                return httpx.Response(
                    200,
                    json={
                        "model": "gpt-4o-mini",
                        "choices": [{"message": {"content": "Check null before calling."}}],
                        "usage": {"prompt_tokens": 10, "completion_tokens": 6, "total_tokens": 16},
                    },
                )
            sse = (
                'data: {"choices": [{"delta": {"content": "Check "}}]}\n\n'
                'data: {"choices": [{"delta": {"content": "null."}}]}\n\n'
                "data: [DONE]\n\n"
            )
            return httpx.Response(200, content=sse.encode("utf-8"))

        transport = httpx.MockTransport(handler)
        client = create_llm_client(
            LLMConfig(provider="openai", model="gpt-4o-mini", api_key="sk-test"),
            transport=transport,
        )
        messages = [LLMMessage(role="user", content="TypeError")]

        resp = _run(client.generate(messages))
        self.assertEqual(resp.content, "Check null before calling.")
        self.assertEqual(resp.usage["total_tokens"], 16)

        async def collect_stream():
            return [chunk async for chunk in client.stream(messages)]

        self.assertEqual(_run(collect_stream()), ["Check ", "null."])

        bad_client = create_llm_client(
            LLMConfig(provider="openai", model="bad-model", api_key="sk-test"),
            transport=transport,
        )
        with self.assertRaises(LLMError):
            _run(bad_client.generate(messages))


class GeminiClientTests(unittest.TestCase):
    def test_generate_and_stream_with_system_prompt(self):
        captured: list[dict] = []

        def handler(request: httpx.Request) -> httpx.Response:
            self.assertEqual(request.headers.get("x-goog-api-key"), "gem-key")
            body = json.loads(request.content.decode("utf-8"))
            captured.append(body)
            if "streamGenerateContent" in str(request.url):
                sse = (
                    'data: {"candidates": [{"content": {"parts": [{"text": "Root "}]}}]}\n\n'
                    'data: {"candidates": [{"content": {"parts": [{"text": "cause."}]}}]}\n\n'
                )
                return httpx.Response(200, content=sse.encode("utf-8"))
            return httpx.Response(
                200,
                json={
                    "candidates": [{"content": {"parts": [{"text": "Root cause."}]}}],
                    "usageMetadata": {
                        "promptTokenCount": 8,
                        "candidatesTokenCount": 3,
                        "totalTokenCount": 11,
                    },
                },
            )

        client = create_llm_client(
            LLMConfig(provider="gemini", model="gemini-2.5-flash", api_key="gem-key"),
            transport=httpx.MockTransport(handler),
        )
        messages = [
            LLMMessage(role="system", content="You are a debugging assistant."),
            LLMMessage(role="user", content="Why KeyError?"),
        ]

        resp = _run(client.generate(messages))
        self.assertEqual(resp.content, "Root cause.")
        self.assertEqual(resp.usage["total_tokens"], 11)
        self.assertIn("systemInstruction", captured[0])

        async def collect_stream():
            return [chunk async for chunk in client.stream(messages)]

        self.assertEqual(_run(collect_stream()), ["Root ", "cause."])
