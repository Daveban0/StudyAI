"""Универсальный адаптер любых OpenAI-совместимых API.

Поддерживает: OpenRouter, Groq, DeepSeek, Mistral, Together AI, Fireworks,
xAI, OpenAI, OpenAI-совместимые эндпоинты Gemini и др.
"""
from __future__ import annotations

import json
import logging
from typing import Any, AsyncIterator

import httpx

logger = logging.getLogger(__name__)

from app.services.ai.base import (
    AIChatResult,
    AIMessage,
    BaseAIProvider,
    ImageAttachment,
)

DEFAULT_BASE_URL = "https://api.openai.com/v1"


class OpenAICompatibleProvider(BaseAIProvider):
    provider_type = "openai_compatible"

    def _endpoint(self) -> str:
        base = self.base_url or DEFAULT_BASE_URL
        return f"{base}/chat/completions"

    def _models_endpoint(self) -> str:
        base = self.base_url or DEFAULT_BASE_URL
        return f"{base}/models"

    def _headers(self) -> dict[str, str]:
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}",
        }
        headers.update(self.extra_headers)  # HTTP-Referer, X-Title и т.п.
        return headers

    # ---------------- построение payload ----------------
    @staticmethod
    def _content_for_message(
        msg: AIMessage, images: list[ImageAttachment] | None
    ) -> Any:
        """Текст или мультимодальный content (изображения — к последнему user)."""
        if images and msg.role == "user" and images:
            # картинки прикрепляются только к последнему user-сообщению —
            # вызывающий код гарантирует это через _images_for_last_user
            content: list[dict[str, Any]] = [{"type": "text", "text": msg.content}]
            for img in images:
                content.append(
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:{img.mime_type};base64,{img.data_b64}"
                        },
                    }
                )
            return content
        return msg.content

    def _payload(
        self,
        messages: list[AIMessage],
        *,
        model: str,
        temperature: float,
        max_tokens: int,
        images: list[ImageAttachment] | None,
        stream: bool,
    ) -> dict[str, Any]:
        last_user_idx = max(
            (i for i, m in enumerate(messages) if m.role == "user"), default=-1
        )
        out_messages: list[dict[str, Any]] = []
        for i, m in enumerate(messages):
            imgs = images if i == last_user_idx else None
            out_messages.append(
                {"role": m.role, "content": self._content_for_message(m, imgs)}
            )
        payload: dict[str, Any] = {
            "model": model,
            "messages": out_messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": stream,
        }
        if stream:
            payload["stream_options"] = {"include_usage": True}
        return payload

    # ---------------- chat ----------------
    async def chat(
        self,
        messages: list[AIMessage],
        *,
        model: str,
        temperature: float = 0.7,
        max_tokens: int = 2048,
        images: list[ImageAttachment] | None = None,
    ) -> AIChatResult:
        self._require_configured()
        client = await self._get_client()
        payload = self._payload(
            messages,
            model=model,
            temperature=temperature,
            max_tokens=max_tokens,
            images=images,
            stream=False,
        )
        try:
            resp = await client.post(
                self._endpoint(), json=payload, headers=self._headers()
            )
        except httpx.HTTPError as exc:
            self.map_transport_error(exc)
            raise  # недостижимо
        if resp.status_code >= 400:
            logger.warning(
                "openai_compatible: HTTP %s от провайдера", resp.status_code
            )
            self.map_http_error(resp.status_code)

        data = resp.json()
        choices = data.get("choices") or []
        content = ""
        finish = None
        if choices:
            content = (choices[0].get("message") or {}).get("content") or ""
            finish = choices[0].get("finish_reason")
        usage = data.get("usage") or {}
        return AIChatResult(
            content=content,
            model=data.get("model") or model,
            prompt_tokens=usage.get("prompt_tokens"),
            completion_tokens=usage.get("completion_tokens"),
            total_tokens=usage.get("total_tokens"),
            finish_reason=finish,
        )

    # ---------------- stream ----------------
    async def stream(
        self,
        messages: list[AIMessage],
        *,
        model: str,
        temperature: float = 0.7,
        max_tokens: int = 2048,
        images: list[ImageAttachment] | None = None,
    ) -> AsyncIterator[str]:
        self._require_configured()
        client = await self._get_client()
        payload = self._payload(
            messages,
            model=model,
            temperature=temperature,
            max_tokens=max_tokens,
            images=images,
            stream=True,
        )
        try:
            async with client.stream(
                "POST",
                self._endpoint(),
                json=payload,
                headers=self._headers(),
            ) as resp:
                if resp.status_code >= 400:
                    await resp.aread()
                    logger.warning(
                        "openai_compatible(stream): HTTP %s", resp.status_code
                    )
                    self.map_http_error(resp.status_code)
                async for line in resp.aiter_lines():
                    if not line or not line.startswith("data:"):
                        continue
                    data_str = line[len("data:"):].strip()
                    if data_str == "[DONE]":
                        break
                    try:
                        chunk = json.loads(data_str)
                    except json.JSONDecodeError:
                        continue
                    choices = chunk.get("choices") or []
                    if choices:
                        delta = choices[0].get("delta") or {}
                        text = delta.get("content")
                        if text:
                            yield text
        except httpx.HTTPError as exc:
            self.map_transport_error(exc)

    # ---------------- список моделей ----------------
    async def list_models(self) -> list[str]:
        self._require_configured()
        client = await self._get_client()
        try:
            resp = await client.get(self._models_endpoint(), headers=self._headers())
        except httpx.HTTPError as exc:
            self.map_transport_error(exc)
            raise
        if resp.status_code >= 400:
            self.map_http_error(resp.status_code)
        data = resp.json()
        items = data.get("data") or data.get("models") or []
        names: list[str] = []
        for item in items:
            if isinstance(item, dict):
                name = item.get("id") or item.get("name")
                if name:
                    names.append(str(name))
        return names
