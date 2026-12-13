"""Общие фикстуры тестов.

ВАЖНО: переменные окружения выставляются ДО импорта приложения,
чтобы get_settings() кэшировал тестовую конфигурацию.
"""
from __future__ import annotations

import os

# --- Тестовое окружение (до импорта app.*) ---
os.environ["ENVIRONMENT"] = "test"
os.environ["LOG_LEVEL"] = "WARNING"
os.environ["JWT_SECRET"] = "test-jwt-secret-value-0123456789"
os.environ["DATABASE_URL"] = "postgresql+asyncpg://test:test@127.0.0.1:5439/test_db"
os.environ["REDIS_URL"] = "redis://127.0.0.1:6399/9"
# Фейковый ключ — проверяем, что он НИКОГДА не попадёт в ответы/логи
os.environ["AI_API_KEY"] = "sk-test-FAKEKEY-should-never-leak-123456"
os.environ["AI_PROVIDER"] = "openai_compatible"
os.environ["AI_BASE_URL"] = "https://example.invalid/v1"
os.environ["AI_CHAT_MODEL"] = "test-model"
os.environ["AI_VISION_MODEL"] = ""  # vision не настроен в тестах
os.environ.pop("AI_VISION_PROVIDER", None)
os.environ.pop("AI_VISION_API_KEY", None)
os.environ.pop("AI_VISION_BASE_URL", None)

from collections.abc import Iterator  # noqa: E402

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402


@pytest.fixture()
def client() -> Iterator[TestClient]:
    """TestClient с очисткой кэша настроек после теста."""
    from app.core.config import get_settings
    from app.main import create_app

    app = create_app()
    with TestClient(app) as c:
        yield c
    get_settings.cache_clear()
