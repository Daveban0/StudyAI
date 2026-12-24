"""Конфигурация Study AI на основе переменных окружения (pydantic-settings).

Все секреты читаются только из окружения/.env и никогда не попадают
на frontend и в логи. Vision-настройки наследуются от текстовых (chat),
если явно не заданы.
"""
from __future__ import annotations

import json
from functools import lru_cache
from typing import Any, Literal
from urllib.parse import quote

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

AIProviderType = Literal["openai_compatible", "gemini", "anthropic"]

APP_VERSION = "0.1.0"


class Settings(BaseSettings):
    """Единый источник настроек приложения."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # ---------- Общее ----------
    ENVIRONMENT: Literal["development", "production", "test"] = "development"
    APP_NAME: str = "Study AI"
    API_V1_PREFIX: str = "/api/v1"
    LOG_LEVEL: str = "INFO"

    # ---------- Безопасность / JWT ----------
    JWT_SECRET: SecretStr = SecretStr("dev-secret-change-me-in-production")
    JWT_REFRESH_SECRET: SecretStr | None = None
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 14
    COOKIE_SECURE: bool = False
    COOKIE_SAMESITE: Literal["lax", "strict", "none"] = "lax"
    # Fernet-ключ для шифрования API-ключей ИИ в БД (пусто — шифрование
    # будет требоваться на этапе настройки админкой; генерируется вручную)
    ENCRYPTION_KEY: str = ""

    # ---------- CORS ----------
    CORS_ORIGINS: str = "http://localhost:5173,http://localhost:8080"

    # ---------- PostgreSQL ----------
    POSTGRES_HOST: str = "localhost"
    POSTGRES_PORT: int = 5432
    POSTGRES_USER: str = "studyai"
    POSTGRES_PASSWORD: str = "studyai"
    POSTGRES_DB: str = "studyai"
    DATABASE_URL: str | None = None  # явный override (используется в docker-compose)

    # ---------- Redis ----------
    REDIS_URL: str = "redis://localhost:6379/0"

    # ---------- ИИ: текстовая модель (chat) ----------
    AI_PROVIDER: AIProviderType = "openai_compatible"
    AI_API_KEY: SecretStr = SecretStr("")
    AI_BASE_URL: str = ""
    AI_CHAT_MODEL: str = ""
    # Публичный адрес Arena API (OpenAI-совместимый шлюз). Можно переопределить
    # в админке полем «Адрес API» или переменной окружения ARENA_BASE_URL.
    ARENA_BASE_URL: str = "https://api.arena.ai/v1"
    AI_TIMEOUT: float = 60.0
    AI_MAX_TOKENS: int = 2048
    AI_TEMPERATURE: float = 0.7
    AI_EXTRA_HEADERS: str = "{}"

    # ---------- ИИ: мультимодальная модель (vision) ----------
    # По умолчанию наследуются от chat-настроек; AI_VISION_MODEL опциональна:
    # без неё разбор фото сообщит, что vision не настроен,
    # а PDF/TXT/MD продолжат работать через текстовую модель.
    AI_VISION_PROVIDER: AIProviderType | None = None
    AI_VISION_API_KEY: SecretStr | None = None
    AI_VISION_BASE_URL: str | None = None
    AI_VISION_MODEL: str | None = None

    # ---------- Лимиты (одинаковые для всех пользователей) ----------
    AI_HOURLY_LIMIT_PER_USER: int = 40
    AI_DAILY_LIMIT_PER_USER: int = 300
    AUTH_RATE_LIMIT_PER_MINUTE: int = 10
    UPLOAD_MAX_BYTES: int = 10 * 1024 * 1024  # 10 МБ

    # ---------- Первый администратор (создаётся при первом запуске) ----------
    INITIAL_ADMIN_EMAIL: str | None = None
    INITIAL_ADMIN_PASSWORD: str | None = None

    # ---------- SMTP (опционально) ----------
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: SecretStr = SecretStr("")
    SMTP_FROM: str = ""
    SMTP_STARTTLS: bool = True

    # ======================= Валидация =======================
    @field_validator("AI_TEMPERATURE")
    @classmethod
    def _validate_temperature(cls, v: float) -> float:
        if not 0.0 <= v <= 2.0:
            raise ValueError("AI_TEMPERATURE должен быть в диапазоне от 0 до 2")
        return v

    @field_validator("AI_MAX_TOKENS")
    @classmethod
    def _validate_max_tokens(cls, v: int) -> int:
        if v < 1:
            raise ValueError("AI_MAX_TOKENS должен быть больше 0")
        return v

    # ======================= Свойства =======================
    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT == "production"

    @property
    def is_test(self) -> bool:
        return self.ENVIRONMENT == "test"

    @property
    def database_url(self) -> str:
        """Асинхронный URL подключения к PostgreSQL."""
        if self.DATABASE_URL:
            return self.DATABASE_URL
        password = quote(self.POSTGRES_PASSWORD, safe="")
        return (
            f"postgresql+asyncpg://{self.POSTGRES_USER}:{password}"
            f"@{self.POSTGRES_HOST}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"
        )

    @property
    def database_sync_url(self) -> str:
        """Синхронный URL (для Alembic миграций)."""
        return self.database_url.replace("+asyncpg", "+psycopg2")

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def jwt_refresh_secret_value(self) -> str:
        if self.JWT_REFRESH_SECRET is not None:
            return self.JWT_REFRESH_SECRET.get_secret_value()
        return self.JWT_SECRET.get_secret_value()

    # ---- ИИ: chat ----
    @property
    def ai_api_key_value(self) -> str | None:
        key = self.AI_API_KEY
        return key.get_secret_value() if key else None

    @property
    def ai_extra_headers(self) -> dict[str, str]:
        """Дополнительные заголовки из AI_EXTRA_HEADERS (JSON-объект)."""
        raw = (self.AI_EXTRA_HEADERS or "").strip()
        if not raw:
            return {}
        try:
            parsed: Any = json.loads(raw)
        except json.JSONDecodeError:
            return {}
        if isinstance(parsed, dict):
            return {str(k): str(v) for k, v in parsed.items()}
        return {}

    # ---- ИИ: vision (наследование от chat) ----
    @property
    def vision_provider(self) -> AIProviderType:
        return self.AI_VISION_PROVIDER or self.AI_PROVIDER

    @property
    def vision_api_key_value(self) -> str:
        if self.AI_VISION_API_KEY is not None:
            return self.AI_VISION_API_KEY.get_secret_value()
        return self.ai_api_key_value

    @property
    def vision_base_url(self) -> str:
        if self.AI_VISION_BASE_URL:
            return self.AI_VISION_BASE_URL
        return self.AI_BASE_URL

    @property
    def vision_model(self) -> str | None:
        """Модель для разбора фото; None → vision не настроен."""
        model = (self.AI_VISION_MODEL or "").strip()
        return model or None

    @property
    def vision_configured(self) -> bool:
        return bool(self.vision_model and self.vision_api_key_value)

    @property
    def chat_configured(self) -> bool:
        return bool(self.AI_CHAT_MODEL and self.ai_api_key_value)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Кэшированный singleton настроек."""
    return Settings()


settings = get_settings()
