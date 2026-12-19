"""Provider-agnostic LLM client abstraction (ESSE-6).

Supports local models (Ollama, vLLM/OpenAI-compatible servers) and cloud APIs
(OpenAI, Google Gemini) using httpx with no extra SDK dependencies.
"""
from __future__ import annotations

import json
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, AsyncIterator

import httpx

from .. import config


class LLMError(RuntimeError):
    """Raised when an LLM provider request fails or returns invalid data."""


class LLMConfigurationError(ValueError):
    """Raised when LLM provider configuration is invalid or incomplete."""


@dataclass(frozen=True)
class LLMMessage:
    """Single chat message passed to an LLM provider."""

    role: str
    content: str


@dataclass(frozen=True)
class LLMConfig:
    """Runtime configuration for an LLM client instance."""

    provider: str = config.LLM_PROVIDER
    model: str = config.LLM_MODEL
    api_key: str = config.LLM_API_KEY
    base_url: str = config.LLM_BASE_URL
    temperature: float = config.LLM_TEMPERATURE
    max_tokens: int = config.LLM_MAX_TOKENS
    timeout_seconds: float = config.LLM_TIMEOUT_SECONDS

    @classmethod
    def from_env(cls) -> LLMConfig:
        """Build configuration from current config/environment defaults."""
        return cls(
            provider=config.LLM_PROVIDER,
            model=config.LLM_MODEL,
            api_key=config.LLM_API_KEY,
            base_url=config.LLM_BASE_URL,
            temperature=config.LLM_TEMPERATURE,
            max_tokens=config.LLM_MAX_TOKENS,
            timeout_seconds=config.LLM_TIMEOUT_SECONDS,
        )


@dataclass(frozen=True)
class LLMResponse:
    """Normalized completion response returned by all LLM providers."""

    content: str
    model: str
    provider: str
    usage: dict[str, int] = field(default_factory=dict)


class BaseLLMClient(ABC):
    """Abstract interface implemented by every LLM provider client."""

    provider_name: str

    def __init__(
        self,
        llm_config: LLMConfig,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.config = llm_config
        self._transport = transport

    def _build_client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            timeout=self.config.timeout_seconds,
            transport=self._transport,
        )

    @abstractmethod
    async def generate(
        self,
        messages: list[LLMMessage],
        *,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> LLMResponse:
        """Generate a complete response for the given chat messages."""

    @abstractmethod
    async def stream(
        self,
        messages: list[LLMMessage],
        *,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> AsyncIterator[str]:
        """Yield text chunks incrementally as they arrive from the provider."""


def _raise_for_status(response: httpx.Response, provider: str) -> None:
    if response.status_code >= 400:
        detail = response.text[:300]
        raise LLMError(f"{provider} request failed ({response.status_code}): {detail}")


class OllamaClient(BaseLLMClient):
    """Client for local Ollama servers (/api/chat)."""

    provider_name = "ollama"
    DEFAULT_BASE_URL = "http://localhost:11434"

    def _endpoint(self) -> str:
        base = (self.config.base_url or self.DEFAULT_BASE_URL).rstrip("/")
        return f"{base}/api/chat"

    def _payload(
        self,
        messages: list[LLMMessage],
        *,
        stream: bool,
        temperature: float | None,
        max_tokens: int | None,
    ) -> dict[str, Any]:
        return {
            "model": self.config.model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "stream": stream,
            "options": {
                "temperature": self.config.temperature if temperature is None else temperature,
                "num_predict": self.config.max_tokens if max_tokens is None else max_tokens,
            },
        }

    async def generate(
        self,
        messages: list[LLMMessage],
        *,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> LLMResponse:
        payload = self._payload(messages, stream=False, temperature=temperature, max_tokens=max_tokens)
        async with self._build_client() as client:
            response = await client.post(self._endpoint(), json=payload)
        _raise_for_status(response, self.provider_name)
        data = response.json()
        content = data.get("message", {}).get("content", "")
        usage = {
            k: int(v)
            for k, v in (
                ("prompt_tokens", data.get("prompt_eval_count")),
                ("completion_tokens", data.get("eval_count")),
            )
            if isinstance(v, int)
        }
        return LLMResponse(
            content=content,
            model=data.get("model", self.config.model),
            provider=self.provider_name,
            usage=usage,
        )

    async def stream(
        self,
        messages: list[LLMMessage],
        *,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> AsyncIterator[str]:
        payload = self._payload(messages, stream=True, temperature=temperature, max_tokens=max_tokens)
        async with self._build_client() as client:
            async with client.stream("POST", self._endpoint(), json=payload) as response:
                _raise_for_status(response, self.provider_name)
                async for line in response.aiter_lines():
                    if not line.strip():
                        continue
                    chunk = json.loads(line)
                    text = chunk.get("message", {}).get("content", "")
                    if text:
                        yield text


class OpenAICompatibleClient(BaseLLMClient):
    """Client for OpenAI and OpenAI-compatible servers (vLLM, Groq, OpenRouter)."""

    provider_name = "openai"
    DEFAULT_BASE_URL = "https://api.openai.com/v1"

    def __init__(
        self,
        llm_config: LLMConfig,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        super().__init__(llm_config, transport=transport)
        # Local OpenAI-compatible servers (e.g. vLLM) may not require an API key when base_url is set.
        if not llm_config.api_key and not llm_config.base_url:
            raise LLMConfigurationError("LLM_API_KEY is required for the openai provider.")

    def _endpoint(self) -> str:
        base = (self.config.base_url or self.DEFAULT_BASE_URL).rstrip("/")
        return f"{base}/chat/completions"

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.config.api_key:
            headers["Authorization"] = f"Bearer {self.config.api_key}"
        return headers

    def _payload(
        self,
        messages: list[LLMMessage],
        *,
        stream: bool,
        temperature: float | None,
        max_tokens: int | None,
    ) -> dict[str, Any]:
        return {
            "model": self.config.model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "stream": stream,
            "temperature": self.config.temperature if temperature is None else temperature,
            "max_tokens": self.config.max_tokens if max_tokens is None else max_tokens,
        }

    async def generate(
        self,
        messages: list[LLMMessage],
        *,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> LLMResponse:
        payload = self._payload(messages, stream=False, temperature=temperature, max_tokens=max_tokens)
        async with self._build_client() as client:
            response = await client.post(self._endpoint(), headers=self._headers(), json=payload)
        _raise_for_status(response, self.provider_name)
        data = response.json()
        choices = data.get("choices") or []
        content = choices[0].get("message", {}).get("content", "") if choices else ""
        raw_usage = data.get("usage") or {}
        usage = {
            k: int(raw_usage[k])
            for k in ("prompt_tokens", "completion_tokens", "total_tokens")
            if isinstance(raw_usage.get(k), int)
        }
        return LLMResponse(
            content=content,
            model=data.get("model", self.config.model),
            provider=self.provider_name,
            usage=usage,
        )

    async def stream(
        self,
        messages: list[LLMMessage],
        *,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> AsyncIterator[str]:
        payload = self._payload(messages, stream=True, temperature=temperature, max_tokens=max_tokens)
        async with self._build_client() as client:
            async with client.stream(
                "POST", self._endpoint(), headers=self._headers(), json=payload
            ) as response:
                _raise_for_status(response, self.provider_name)
                async for line in response.aiter_lines():
                    if not line.startswith("data: "):
                        continue
                    data_str = line[6:].strip()
                    if data_str == "[DONE]":
                        break
                    chunk = json.loads(data_str)
                    choices = chunk.get("choices") or []
                    if not choices:
                        continue
                    text = choices[0].get("delta", {}).get("content", "")
                    if text:
                        yield text


class GeminiClient(BaseLLMClient):
    """Client for Google Gemini REST API (generateContent / streamGenerateContent)."""

    provider_name = "gemini"
    DEFAULT_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"

    def __init__(
        self,
        llm_config: LLMConfig,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        super().__init__(llm_config, transport=transport)
        if not llm_config.api_key:
            raise LLMConfigurationError("LLM_API_KEY is required for the gemini provider.")

    def _endpoint(self, *, stream: bool) -> str:
        base = (self.config.base_url or self.DEFAULT_BASE_URL).rstrip("/")
        action = "streamGenerateContent?alt=sse" if stream else "generateContent"
        return f"{base}/models/{self.config.model}:{action}"

    def _headers(self) -> dict[str, str]:
        return {
            "Content-Type": "application/json",
            "x-goog-api-key": self.config.api_key,
        }

    def _payload(
        self,
        messages: list[LLMMessage],
        *,
        temperature: float | None,
        max_tokens: int | None,
    ) -> dict[str, Any]:
        system_parts = [m.content for m in messages if m.role == "system"]
        contents = [
            {
                "role": "model" if m.role == "assistant" else "user",
                "parts": [{"text": m.content}],
            }
            for m in messages
            if m.role != "system"
        ]
        payload: dict[str, Any] = {
            "contents": contents,
            "generationConfig": {
                "temperature": self.config.temperature if temperature is None else temperature,
                "maxOutputTokens": self.config.max_tokens if max_tokens is None else max_tokens,
            },
        }
        if system_parts:
            payload["systemInstruction"] = {"parts": [{"text": "\n\n".join(system_parts)}]}
        return payload

    @staticmethod
    def _extract_text(data: dict[str, Any]) -> str:
        candidates = data.get("candidates") or []
        if not candidates:
            return ""
        parts = candidates[0].get("content", {}).get("parts") or []
        return "".join(part.get("text", "") for part in parts if isinstance(part, dict))

    async def generate(
        self,
        messages: list[LLMMessage],
        *,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> LLMResponse:
        payload = self._payload(messages, temperature=temperature, max_tokens=max_tokens)
        async with self._build_client() as client:
            response = await client.post(
                self._endpoint(stream=False), headers=self._headers(), json=payload
            )
        _raise_for_status(response, self.provider_name)
        data = response.json()
        meta = data.get("usageMetadata") or {}
        usage = {
            k: int(v)
            for k, v in (
                ("prompt_tokens", meta.get("promptTokenCount")),
                ("completion_tokens", meta.get("candidatesTokenCount")),
                ("total_tokens", meta.get("totalTokenCount")),
            )
            if isinstance(v, int)
        }
        return LLMResponse(
            content=self._extract_text(data),
            model=self.config.model,
            provider=self.provider_name,
            usage=usage,
        )

    async def stream(
        self,
        messages: list[LLMMessage],
        *,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> AsyncIterator[str]:
        payload = self._payload(messages, temperature=temperature, max_tokens=max_tokens)
        async with self._build_client() as client:
            async with client.stream(
                "POST", self._endpoint(stream=True), headers=self._headers(), json=payload
            ) as response:
                _raise_for_status(response, self.provider_name)
                async for line in response.aiter_lines():
                    if not line.startswith("data: "):
                        continue
                    chunk = json.loads(line[6:].strip())
                    text = self._extract_text(chunk)
                    if text:
                        yield text


PROVIDER_REGISTRY: dict[str, type[BaseLLMClient]] = {
    "ollama": OllamaClient,
    "openai": OpenAICompatibleClient,
    "vllm": OpenAICompatibleClient,
    "gemini": GeminiClient,
}


def create_llm_client(
    llm_config: LLMConfig | None = None,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> BaseLLMClient:
    """Instantiate an LLM client for the configured provider."""
    cfg = llm_config or LLMConfig.from_env()
    provider_key = cfg.provider.strip().lower()
    client_cls = PROVIDER_REGISTRY.get(provider_key)
    if client_cls is None:
        supported = ", ".join(sorted(PROVIDER_REGISTRY))
        raise LLMConfigurationError(
            f"Unsupported LLM provider '{cfg.provider}'. Supported providers: {supported}."
        )
    if not cfg.model or not cfg.model.strip():
        raise LLMConfigurationError("LLM_MODEL cannot be empty.")
    return client_cls(cfg, transport=transport)
