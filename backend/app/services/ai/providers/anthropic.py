"""Нативный адаптер Anthropic Claude API (/v1/messages)."""
from __future__ import annotations

import json
import logging
from typing import Any, AsyncIterator

import httpx

from app.services.ai.base import (
    AIChatResult,
    AIMessage,
    BaseAIProvider,
    ImageAttachment,
)

logger = logging.getLogger(__name__)

DEFAULT_BASE_URL = "https://api.anthropic.com"
ANTHROPIC_VERSION = "2023-06-01"


class AnthropicProvider(BaseAIProvider):
    provider_type = "anthropic"

    def _headers(self) -> dict[str, str]:
        headers = {
            "Content-Type": "application/json",
            "x-api-key": self.api_key,
            "anthropic-version": ANTHROPIC_VERSION,
        }
        headers.update(self.extra_headers)
        return headers

    def _endpoint(self) -> str:
        base = self.base_url or DEFAULT_BASE_URL
        return f"{base}/v1/messages"

    # ---------------- payload ----------------
    @staticmethod
    def _content(msg: AIMessage, images: list[ImageAttachment] | None) -> Any:
        if images:
            blocks: list[dict[str, Any]] = [{"type": "text", "text": msg.content}]
            for img in images:
                blocks.append(
                    {
                        "type": "image",
                        "source": {
                            "type": "base64",
                            "media_type": img.mime_type,
                            "data": img.data_b64,
                        },
                    }
                )
            return blocks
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
        system = "\n\n".join(m.content for m in messages if m.role == "system")
        last_user_idx = max(
            (i for i, m in enumerate(messages) if m.role == "user"), default=-1
        )
        out: list[dict[str, Any]] = []
        for i, m in enumerate(messages):
            if m.role == "system":
                continue
            imgs = images if i == last_user_idx else None
            out.append({"role": m.role, "content": self._content(m, imgs)})
        payload: dict[str, Any] = {
            "model": model,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "messages": out,
            "stream": stream,
        }
        if system:
            payload["system"] = system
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
            raise
        if resp.status_code >= 400:
            logger.warning("anthropic: HTTP %s от провайдера", resp.status_code)
            self.map_http_error(resp.status_code)

        data = resp.json()
        blocks = data.get("content") or []
        text = "".join(b.get("text") or "" for b in blocks if b.get("type") == "text")
        usage = data.get("usage") or {}
        prompt = usage.get("input_tokens")
        completion = usage.get("output_tokens")
        total = (prompt or 0) + (completion or 0) or None
        return AIChatResult(
            content=text,
            model=data.get("model") or model,
            prompt_tokens=prompt,
            completion_tokens=completion,
            total_tokens=total,
            finish_reason=data.get("stop_reason"),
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
                "POST", self._endpoint(), json=payload, headers=self._headers()
            ) as resp:
                if resp.status_code >= 400:
                    await resp.aread()
                    logger.warning("anthropic(stream): HTTP %s", resp.status_code)
                    self.map_http_error(resp.status_code)
                async for line in resp.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    data_str = line[len("data:"):].strip()
                    try:
                        event = json.loads(data_str)
                    except json.JSONDecodeError:
                        continue
                    etype = event.get("type")
                    if etype == "content_block_delta":
                        delta = event.get("delta") or {}
                        if delta.get("type") == "text_delta":
                            text = delta.get("text")
                            if text:
                                yield text
                    elif etype == "error":
                        logger.warning("anthropic: событие error в потоке")
                        raise RuntimeError("anthropic stream error")
        except httpx.HTTPError as exc:
            self.map_transport_error(exc)

    # ---------------- список моделей ----------------
    async def list_models(self) -> list[str]:
        self._require_configured()
        client = await self._get_client()
        base = self.base_url or DEFAULT_BASE_URL
        try:
            resp = await client.get(
                f"{base}/v1/models", headers=self._headers()
            )
        except httpx.HTTPError as exc:
            self.map_transport_error(exc)
            raise
        if resp.status_code >= 400:
            self.map_http_error(resp.status_code)
        data = resp.json()
        return [
            str(item.get("id"))
            for item in data.get("data") or []
            if item.get("id")
        ]
