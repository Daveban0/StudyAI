"""Тесты AI-адаптеров на httpx.MockTransport (без сети)."""
from __future__ import annotations

import json

import httpx
import pytest

from app.core.exceptions import AIProviderError, ExternalServiceError
from app.services.ai.base import AIMessage, ImageAttachment
from app.services.ai.factory import (
    PROVIDER_REGISTRY,
    AIConfig,
    create_provider,
    load_env_config,
)
from app.services.ai.providers import (
    AnthropicProvider,
    GeminiProvider,
    OpenAICompatibleProvider,
)

MESSAGES = [
    AIMessage(role="system", content="Ты репетитор."),
    AIMessage(role="user", content="Реши: 2+2"),
]


def make_provider(cls, handler, **kwargs):
    transport = httpx.MockTransport(handler)
    client = httpx.AsyncClient(transport=transport)
    kwargs.setdefault("base_url", "https://api.test/v1")
    return cls(api_key="test-key", client=client, **kwargs), client


# ================= OpenAI-compatible =================
async def test_openai_chat_parses_result() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v1/chat/completions"
        assert request.headers["Authorization"] == "Bearer test-key"
        body = json.loads(request.content)
        assert body["model"] == "test-model"
        assert body["stream"] is False
        return httpx.Response(
            200,
            json={
                "model": "test-model",
                "choices": [
                    {"message": {"role": "assistant", "content": "Ответ: 4"},
                     "finish_reason": "stop"}
                ],
                "usage": {
                    "prompt_tokens": 10,
                    "completion_tokens": 5,
                    "total_tokens": 15,
                },
            },
        )

    provider, client = make_provider(OpenAICompatibleProvider, handler)
    result = await provider.chat(MESSAGES, model="test-model")
    assert result.content == "Ответ: 4"
    assert result.total_tokens == 15
    assert result.model == "test-model"
    await client.aclose()


async def test_openai_stream_yields_deltas() -> None:
    lines = [
        'data: {"choices":[{"delta":{"content":"Привет"}}]}',
        'data: {"choices":[{"delta":{"content":", мир"}}]}',
        "data: [DONE]",
    ]
    body = "\n".join(lines)

    def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        assert payload["stream"] is True
        return httpx.Response(200, text=body, headers={"Content-Type": "text/event-stream"})

    provider, client = make_provider(OpenAICompatibleProvider, handler)
    chunks = [c async for c in provider.stream(MESSAGES, model="m")]
    assert chunks == ["Привет", ", мир"]
    await client.aclose()


async def test_openai_maps_401_to_safe_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": {"message": "bad key sk-secret"}})

    provider, client = make_provider(OpenAICompatibleProvider, handler)
    with pytest.raises(AIProviderError) as exc:
        await provider.chat(MESSAGES, model="m")
    assert "sk-secret" not in str(exc.value.message)
    assert "API-ключ" in str(exc.value.message)
    await client.aclose()


async def test_openai_maps_429_and_5xx() -> None:
    def handler429(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429)

    provider, client = make_provider(OpenAICompatibleProvider, handler429)
    with pytest.raises(AIProviderError) as exc:
        await provider.chat(MESSAGES, model="m")
    assert "429" in str(exc.value.message)
    await client.aclose()

    def handler500(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503)

    provider2, client2 = make_provider(OpenAICompatibleProvider, handler500)
    with pytest.raises(ExternalServiceError):
        await provider2.chat(MESSAGES, model="m")
    await client2.aclose()


async def test_openai_list_models() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v1/models"
        return httpx.Response(
            200, json={"data": [{"id": "model-a"}, {"id": "model-b"}]}
        )

    provider, client = make_provider(OpenAICompatibleProvider, handler)
    models = await provider.list_models()
    assert models == ["model-a", "model-b"]
    await client.aclose()


# ================= Gemini =================
async def test_gemini_chat_and_stream() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        # ключ — заголовок, а не URL
        assert request.headers["x-goog-api-key"] == "test-key"
        assert "key=" not in str(request.url)
        if ":generateContent" in str(request.url):
            return httpx.Response(
                200,
                json={
                    "candidates": [
                        {"content": {"parts": [{"text": "Ответ гемини"}]}}
                    ],
                    "usageMetadata": {
                        "promptTokenCount": 7,
                        "candidatesTokenCount": 3,
                        "totalTokenCount": 10,
                    },
                },
            )
        body = 'data: {"candidates":[{"content":{"parts":[{"text":"A"}]}}]}\n'
        body += 'data: {"candidates":[{"content":{"parts":[{"text":"B"}]}}]}\n'
        return httpx.Response(200, text=body)

    provider, client = make_provider(
        GeminiProvider, handler, base_url="https://gemini.test/v1beta"
    )
    result = await provider.chat(MESSAGES, model="gemini-test")
    assert result.content == "Ответ гемини"
    assert result.total_tokens == 10

    chunks = [c async for c in provider.stream(MESSAGES, model="gemini-test")]
    assert chunks == ["A", "B"]
    await client.aclose()


# ================= Anthropic =================
async def test_anthropic_chat_and_stream() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["x-api-key"] == "test-key"
        assert request.headers["anthropic-version"]
        body = json.loads(request.content)
        if request.url.path.endswith("/v1/messages") and not body.get("stream"):
            return httpx.Response(
                200,
                json={
                    "model": "claude-test",
                    "content": [{"type": "text", "text": "Ответ клауды"}],
                    "usage": {"input_tokens": 12, "output_tokens": 6},
                    "stop_reason": "end_turn",
                },
            )
        events = (
            'data: {"type":"content_block_delta","delta":{"type":"text_delta","text":"Здравствуй"}}\n'
            'data: {"type":"content_block_delta","delta":{"type":"text_delta","text":"!"}}\n'
        )
        return httpx.Response(200, text=events)

    provider, client = make_provider(
        AnthropicProvider, handler, base_url="https://anthropic.test"
    )
    result = await provider.chat(MESSAGES, model="claude-test")
    assert result.content == "Ответ клауды"
    assert result.prompt_tokens == 12
    assert result.total_tokens == 18

    chunks = [c async for c in provider.stream(MESSAGES, model="claude-test")]
    assert chunks == ["Здравствуй", "!"]
    await client.aclose()


# ================= Vision =================
async def test_openai_sends_image_block_for_vision() -> None:
    captured: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "ok"}}], "model": "m"},
        )

    provider, client = make_provider(OpenAICompatibleProvider, handler)
    images = [ImageAttachment(data_b64="QUJD", mime_type="image/png")]
    await provider.chat(MESSAGES, model="m", images=images)
    last_msg = captured["body"]["messages"][-1]
    assert last_msg["role"] == "user"
    assert last_msg["content"][1]["image_url"]["url"].startswith("data:image/png;base64,")
    await client.aclose()


# ================= Фабрика =================
def test_factory_creates_registered_providers() -> None:
    cfg = AIConfig(
        provider="gemini",
        api_key="k",
        base_url="",
        model="m",
        temperature=0.7,
        max_tokens=100,
        timeout=10,
    )
    provider = create_provider(cfg)
    assert isinstance(provider, GeminiProvider)
    assert set(PROVIDER_REGISTRY) == {"openai_compatible", "gemini", "anthropic"}


def test_load_env_config_chat_and_vision() -> None:
    chat = load_env_config("chat")
    vision = load_env_config("vision")
    assert chat.provider == "openai_compatible"
    # vision наследует chat, если AI_VISION_* не заданы
    assert vision.provider == chat.provider
    assert vision.api_key == chat.api_key
