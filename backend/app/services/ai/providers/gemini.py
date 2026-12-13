"""Нативный адаптер Google Gemini (Google AI Studio API).

API-ключ передаётся заголовком x-goog-api-key (не попадает в URL/логи).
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

DEFAULT_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"


class GeminiProvider(BaseAIProvider):
    provider_type = "gemini"

    def _headers(self) -> dict[str, str]:
        headers = {
            "Content-Type": "application/json",
            "x-goog-api-key": self.api_key,
        }
        headers.update(self.extra_headers)
        return headers

    def _generate_url(self, model: str, *, stream: bool) -> str:
        base = self.base_url or DEFAULT_BASE_URL
        method = "streamGenerateContent?alt=sse" if stream else "generateContent"
        return f"{base}/models/{model}:{method}"

    # ---------------- payload ----------------
    @staticmethod
    def _parts(msg: AIMessage, images: list[ImageAttachment] | None) -> list[dict]:
        parts: list[dict] = [{"text": msg.content}]
        if images:
            for img in images:
                parts.append(
                    {
                        "inline_data": {
                            "mime_type": img.mime_type,
                            "data": img.data_b64,
                        }
                    }
                )
        return parts

    def _payload(
        self,
        messages: list[AIMessage],
        *,
        temperature: float,
        max_tokens: int,
        images: list[ImageAttachment] | None,
    ) -> dict[str, Any]:
        system_parts = [
            {"text": m.content} for m in messages if m.role == "system"
        ]
        contents: list[dict[str, Any]] = []
        last_user_idx = max(
            (i for i, m in enumerate(messages) if m.role == "user"), default=-1
        )
        for i, m in enumerate(messages):
            if m.role == "system":
                continue
            role = "model" if m.role == "assistant" else "user"
            imgs = images if i == last_user_idx else None
            contents.append({"role": role, "parts": self._parts(m, imgs)})

        payload: dict[str, Any] = {
            "contents": contents,
            "generationConfig": {
                "temperature": temperature,
                "maxOutputTokens": max_tokens,
            },
        }
        if system_parts:
            payload["systemInstruction"] = {"parts": system_parts}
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
            messages, temperature=temperature, max_tokens=max_tokens, images=images
        )
        try:
            resp = await client.post(
                self._generate_url(model, stream=False),
                json=payload,
                headers=self._headers(),
            )
        except httpx.HTTPError as exc:
            self.map_transport_error(exc)
            raise
        if resp.status_code >= 400:
            logger.warning("gemini: HTTP %s от провайдера", resp.status_code)
            self.map_http_error(resp.status_code)

        data = resp.json()
        candidates = data.get("candidates") or []
        text = ""
        finish = None
        if candidates:
            cand = candidates[0]
            parts = (cand.get("content") or {}).get("parts") or []
            text = "".join(p.get("text") or "" for p in parts if not p.get("thought"))
            finish = cand.get("finishReason")
        usage = data.get("usageMetadata") or {}
        return AIChatResult(
            content=text,
            model=model,
            prompt_tokens=usage.get("promptTokenCount"),
            completion_tokens=usage.get("candidatesTokenCount"),
            total_tokens=usage.get("totalTokenCount"),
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
            messages, temperature=temperature, max_tokens=max_tokens, images=images
        )
        try:
            async with client.stream(
                "POST",
                self._generate_url(model, stream=True),
                json=payload,
                headers=self._headers(),
            ) as resp:
                if resp.status_code >= 400:
                    await resp.aread()
                    logger.warning("gemini(stream): HTTP %s", resp.status_code)
                    self.map_http_error(resp.status_code)
                async for line in resp.aiter_lines():
                    if not line or not line.startswith("data:"):
                        continue
                    try:
                        chunk = json.loads(line[len("data:"):].strip())
                    except json.JSONDecodeError:
                        continue
                    candidates = chunk.get("candidates") or []
                    if candidates:
                        parts = (candidates[0].get("content") or {}).get("parts") or []
                        for part in parts:
                            text = part.get("text")
                            if text:
                                yield text
        except httpx.HTTPError as exc:
            self.map_transport_error(exc)

    # ---------------- список моделей ----------------
    async def list_models(self) -> list[str]:
        self._require_configured()
        client = await self._get_client()
        base = self.base_url or DEFAULT_BASE_URL
        try:
            resp = await client.get(f"{base}/models", headers=self._headers())
        except httpx.HTTPError as exc:
            self.map_transport_error(exc)
            raise
        if resp.status_code >= 400:
            self.map_http_error(resp.status_code)
        data = resp.json()
        names = []
        for item in data.get("models") or []:
            name = item.get("name", "")
            names.append(name.removeprefix("models/"))
        return names
