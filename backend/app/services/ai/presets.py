"""Автоопределение ИИ-провайдера по API-ключу.

Зачем: пользователю не нужно выбирать провайдера, адрес API и модель —
достаточно вставить ключ. Провайдер определяется по префиксу ключа,
адрес и модель берутся из пресета. Всё это можно переопределить вручную
в расширенных настройках админки.
"""
from __future__ import annotations

from dataclasses import dataclass

from app.core.config import settings as app_settings


@dataclass(frozen=True)
class ProviderPreset:
    """Готовые настройки провайдера: ключ, адрес и модели по умолчанию."""

    provider: str
    label: str
    base_url: str
    chat_model: str
    vision_model: str
    # Префиксы ключей (проверяются в указанном порядке)
    key_prefixes: tuple[str, ...]
    hint: str


PRESETS: tuple[ProviderPreset, ...] = (
    ProviderPreset(
        provider="openai_compatible",
        label="Arena API",
        # Адрес переопределяется ARENA_BASE_URL или полем «Адрес API» в админке;
        # модель подбирается автоматически по списку моделей шлюза.
        base_url=app_settings.ARENA_BASE_URL,
        chat_model="",
        vision_model="",
        key_prefixes=("arena-", "sk-arena-", "ar-"),
        hint="ключи Arena API начинаются на arena-…",
    ),
    ProviderPreset(
        provider="gemini",
        label="Google Gemini",
        base_url="https://generativelanguage.googleapis.com/v1beta",
        chat_model="gemini-2.0-flash",
        vision_model="gemini-2.0-flash",
        key_prefixes=("AIza",),
        hint="ключи Google AI Studio начинаются на AIza…",
    ),
    ProviderPreset(
        provider="anthropic",
        label="Anthropic Claude",
        base_url="https://api.anthropic.com",
        chat_model="claude-3-5-haiku-latest",
        vision_model="claude-3-5-haiku-latest",
        key_prefixes=("sk-ant-",),
        hint="ключи Anthropic начинаются на sk-ant-…",
    ),
    ProviderPreset(
        provider="openai_compatible",
        label="OpenRouter",
        base_url="https://openrouter.ai/api/v1",
        chat_model="openai/gpt-4o-mini",
        vision_model="openai/gpt-4o-mini",
        key_prefixes=("sk-or-", "sk-or-v1-"),
        hint="ключи OpenRouter начинаются на sk-or-…",
    ),
    ProviderPreset(
        provider="openai_compatible",
        label="Groq",
        base_url="https://api.groq.com/openai/v1",
        chat_model="llama-3.3-70b-versatile",
        vision_model="llama-3.2-90b-vision-preview",
        key_prefixes=("gsk_",),
        hint="ключи Groq начинаются на gsk_…",
    ),
    ProviderPreset(
        provider="openai_compatible",
        label="xAI Grok",
        base_url="https://api.x.ai/v1",
        chat_model="grok-2-latest",
        vision_model="grok-2-vision-latest",
        key_prefixes=("xai-",),
        hint="ключи xAI начинаются на xai-…",
    ),
    ProviderPreset(
        provider="openai_compatible",
        label="OpenAI",
        base_url="https://api.openai.com/v1",
        chat_model="gpt-4o-mini",
        vision_model="gpt-4o-mini",
        key_prefixes=("sk-proj-", "sk-"),
        hint="ключи OpenAI начинаются на sk-…",
    ),
)

# Что показываем в интерфейсе как подсказку
SUPPORTED_HINT = ", ".join(
    f"{p.label} ({p.key_prefixes[0]}…)" for p in PRESETS
)


# Провайдер по умолчанию для «своего шлюза» (адрес указывает админ)
CUSTOM_PRESET = ProviderPreset(
    provider="openai_compatible",
    label="Свой шлюз (OpenAI-совместимый)",
    base_url="",
    chat_model="",
    vision_model="",
    key_prefixes=(),
    hint="укажите адрес API вручную",
)


def detect_preset(api_key: str) -> ProviderPreset | None:
    """Провайдер по префиксу ключа. None — если префикс неизвестен."""
    key = (api_key or "").strip()
    if not key:
        return None
    for preset in PRESETS:
        if any(key.startswith(prefix) for prefix in preset.key_prefixes):
            return preset
    return None


def preset_by_label(label: str) -> ProviderPreset | None:
    for preset in PRESETS:
        if preset.label.lower() == label.strip().lower():
            return preset
    return None
