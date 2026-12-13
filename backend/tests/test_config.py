"""Тесты конфигурации: наследование vision-настроек, парсинг, безопасность."""
from __future__ import annotations

import pytest
from pydantic import SecretStr

from app.core.config import Settings, get_settings


def test_settings_loads_test_env() -> None:
    s = get_settings()
    assert s.is_test
    assert s.AI_PROVIDER == "openai_compatible"
    assert s.AI_CHAT_MODEL == "test-model"


def test_vision_inherits_from_chat_by_default() -> None:
    """Без AI_VISION_* vision берёт chat-провайдера, ключ и base_url."""
    s = Settings(
        AI_PROVIDER="gemini",
        AI_API_KEY="gemini-key-123",
        AI_BASE_URL="https://gemini.example/v1beta",
        AI_CHAT_MODEL="gemini-chat",
        AI_VISION_MODEL="",  # не задана
    )
    assert s.vision_provider == "gemini"
    assert s.vision_api_key_value == "gemini-key-123"
    assert s.vision_base_url == "https://gemini.example/v1beta"
    assert s.vision_model is None
    assert s.vision_configured is False
    assert s.chat_configured is True


def test_vision_explicit_overrides_chat() -> None:
    s = Settings(
        AI_PROVIDER="openai_compatible",
        AI_API_KEY="chat-key",
        AI_BASE_URL="https://chat.example/v1",
        AI_CHAT_MODEL="chat-model",
        AI_VISION_PROVIDER="gemini",
        AI_VISION_API_KEY="vision-key",
        AI_VISION_BASE_URL="https://vision.example/v1beta",
        AI_VISION_MODEL="vision-model",
    )
    assert s.vision_provider == "gemini"
    assert s.vision_api_key_value == "vision-key"
    assert s.vision_base_url == "https://vision.example/v1beta"
    assert s.vision_configured is True


def test_vision_configured_requires_model_and_key() -> None:
    s = Settings(AI_API_KEY="k", AI_CHAT_MODEL="m", AI_VISION_MODEL="")
    assert s.vision_configured is False
    s2 = Settings(AI_API_KEY="", AI_CHAT_MODEL="m", AI_VISION_MODEL="v")
    assert s2.vision_configured is False


def test_ai_extra_headers_parsing() -> None:
    s = Settings(
        AI_EXTRA_HEADERS='{"HTTP-Referer": "https://site.example", "X-Title": "Study AI"}'
    )
    assert s.ai_extra_headers == {
        "HTTP-Referer": "https://site.example",
        "X-Title": "Study AI",
    }
    # битый JSON → пустой dict, а не падение
    assert Settings(AI_EXTRA_HEADERS="{broken").ai_extra_headers == {}
    assert Settings(AI_EXTRA_HEADERS="").ai_extra_headers == {}


def test_api_key_is_secretstr_never_plain_in_repr() -> None:
    s = Settings(AI_API_KEY="sk-super-secret-000")
    assert isinstance(s.AI_API_KEY, SecretStr)
    assert "sk-super-secret-000" not in repr(s)
    assert "sk-super-secret-000" not in str(s.model_dump())


def test_temperature_validation() -> None:
    with pytest.raises(Exception):
        Settings(AI_TEMPERATURE=5.0)


def test_cors_origins_parsing() -> None:
    s = Settings(CORS_ORIGINS="http://a.example, http://b.example ,")
    assert s.cors_origins_list == ["http://a.example", "http://b.example"]


def test_database_url_composition_and_override() -> None:
    s = Settings(
        DATABASE_URL=None,  # явно отключаем env-override
        POSTGRES_USER="u",
        POSTGRES_PASSWORD="p@ss/word",
        POSTGRES_HOST="db.host",
        POSTGRES_PORT=5433,
        POSTGRES_DB="study",
    )
    assert s.database_url.startswith("postgresql+asyncpg://u:")
    assert "p%40ss%2Fword" in s.database_url  # пароль URL-энкодится
    assert s.database_sync_url.startswith("postgresql+psycopg2://")

    override = Settings(DATABASE_URL="postgresql+asyncpg://x:y@h:5432/z")
    assert override.database_url == "postgresql+asyncpg://x:y@h:5432/z"
    assert override.database_sync_url == "postgresql+psycopg2://x:y@h:5432/z"
