"""Тесты админ-панели: доступ, настройки ИИ (маскировка/шифрование),
SSRF-защита URL, лимиты, блокировки, роли, объявления, проверка соединения.
"""
from __future__ import annotations

import asyncio

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.security import CSRF_COOKIE
from app.database.models import AIProviderSetting, User
from app.utils.url_guard import ensure_safe_base_url

CSRF_URL = "/api/v1/auth/csrf"
REGISTER_URL = "/api/v1/auth/register"
ADMIN = "/api/v1/admin"
FAKE_ENV_KEY = "sk-test-FAKEKEY-should-never-leak-123456"


def csrf_headers(client: TestClient) -> dict[str, str]:
    """Двойная отправка: cooke + заголовок. Заголовок запоминаем в клиенте."""
    client.get(CSRF_URL)
    token = client.cookies.get(CSRF_COOKIE)
    assert token
    client.headers["X-CSRF-Token"] = token
    return {"X-CSRF-Token": token}


def make_user(client: TestClient, email: str = "user@example.com") -> int:
    r = client.post(
        REGISTER_URL,
        json={"email": email, "name": "Пользователь", "password": "Parol123"},
        headers=csrf_headers(client),
    )
    assert r.status_code == 201, r.text
    return int(r.json()["user"]["id"])


def login(client: TestClient, email: str, password: str = "Parol123") -> None:
    r = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
        headers=csrf_headers(client),
    )
    assert r.status_code == 200, r.text


def promote_to_admin(client: TestClient, user_id: int) -> None:
    """Прямое изменение роли в БД через psycopg2 (без event loop pytest).

    В проде администратор создаётся bootstrap-ом из INITIAL_ADMIN_*.
    """
    import os
    from urllib.parse import parse_qs, urlparse

    import psycopg2

    parsed = urlparse(os.environ["DATABASE_URL"])
    host = parse_qs(parsed.query)["host"][0]
    conn = psycopg2.connect(host=host, dbname="studyai_test", user="postgres")
    conn.autocommit = True
    try:
        with conn.cursor() as cur:
            cur.execute("UPDATE users SET role = 'admin' WHERE id = %s", (user_id,))
            assert cur.rowcount == 1
    finally:
        conn.close()


@pytest.fixture()
def admin_id(client: TestClient) -> int:
    uid = make_user(client, "admin@example.com")
    promote_to_admin(client, uid)
    return uid


# ============================ Доступ ============================
def test_admin_endpoints_require_role(client: TestClient) -> None:
    make_user(client)
    r = client.get(f"{ADMIN}/overview")
    assert r.status_code == 403
    assert "администратора" in r.json()["detail"].lower()


def test_admin_endpoints_require_auth(client: TestClient) -> None:
    r = client.get(f"{ADMIN}/overview")
    assert r.status_code == 401


def test_admin_overview(client: TestClient, admin_id: int) -> None:
    make_user(client, "second@example.com")
    login(client, "admin@example.com")
    r = client.get(f"{ADMIN}/overview")
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["users_total"] == 2
    assert data["database"] in ("ok", "error")
    assert isinstance(data["recent_errors"], list)
    assert "ai_chat_configured" in data


# ======================= Настройки ИИ =======================
def test_ai_settings_default_from_env_and_masked(
    client: TestClient, admin_id: int
) -> None:
    r = client.get(f"{ADMIN}/ai-settings/chat")
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["source"] == "env"
    assert data["use_env"] is True
    assert data["provider"] == "openai_compatible"
    assert data["api_key_configured"] is True
    # Ключ из .env не утекает: только маска
    assert data["api_key_masked"] != FAKE_ENV_KEY
    assert "***" in data["api_key_masked"]
    assert FAKE_ENV_KEY not in r.text
    assert FAKE_ENV_KEY not in data["env"].get("api_key_masked", "")


def test_save_ai_settings_encrypts_key(client: TestClient, admin_id: int) -> None:
    secret = "sk-db-secret-key-987654321"
    r = client.put(
        f"{ADMIN}/ai-settings/chat",
        json={
            "provider": "openai_compatible",
            "base_url": "https://api.groq.com/openai",
            "model": "llama-3.1-8b-instant",
            "api_key": secret,
            "timeout": 45,
            "temperature": 0.5,
            "max_tokens": 1024,
            "extra_headers": {"HTTP-Referer": "https://study.ai"},
        },
    )
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["source"] == "db"
    assert data["use_env"] is False
    assert data["model"] == "llama-3.1-8b-instant"
    assert data["api_key_configured"] is True
    assert data["api_key_masked"] == "sk-d***4321"
    # Ключ не попал ни в ответ API, ни в БД открытым текстом
    assert secret not in r.text

    import os
    from urllib.parse import parse_qs, urlparse

    import psycopg2

    host = parse_qs(urlparse(os.environ["DATABASE_URL"]).query)["host"][0]
    conn = psycopg2.connect(host=host, dbname="studyai_test", user="postgres")
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT use_env, api_key_encrypted, model FROM ai_provider_settings "
                "WHERE scope = 'chat'"
            )
            row = cur.fetchone()
    finally:
        conn.close()
    assert row is not None
    use_env, encrypted, model = row
    assert use_env is False
    assert encrypted and secret not in encrypted
    assert model == "llama-3.1-8b-instant"


def test_save_ai_settings_rejects_ssrf_urls(client: TestClient, admin_id: int) -> None:
    for bad in (
        "http://127.0.0.1:8000/v1",
        "http://169.254.169.254/latest/meta-data",
        "http://localhost/v1",
        "http://10.0.0.5/v1",
        "ftp://example.com",
        "https://user:pass@example.com/v1",
    ):
        r = client.put(
            f"{ADMIN}/ai-settings/chat",
            json={"provider": "openai_compatible", "base_url": bad, "model": "m"},
        )
        assert r.status_code == 422, f"{bad} должно быть отклонено, получено {r.status_code}"


def test_save_ai_settings_requires_model(client: TestClient, admin_id: int) -> None:
    r = client.put(
        f"{ADMIN}/ai-settings/chat",
        json={"provider": "openai_compatible", "base_url": "", "model": "  "},
    )
    assert r.status_code == 422


def test_reset_ai_settings(client: TestClient, admin_id: int) -> None:
    client.put(
        f"{ADMIN}/ai-settings/chat",
        json={"provider": "gemini", "model": "gemini-2.0-flash", "api_key": "AIza-secret-123456"},
    )
    assert client.get(f"{ADMIN}/ai-settings/chat").json()["source"] == "db"
    r = client.post(f"{ADMIN}/ai-settings/chat/reset")
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["source"] == "env"
    assert data["use_env"] is True
    assert data["provider"] == "openai_compatible"
    assert data["model"] == settings.AI_CHAT_MODEL


def test_vision_settings_inherit_env(client: TestClient, admin_id: int) -> None:
    r = client.get(f"{ADMIN}/ai-settings/vision")
    assert r.status_code == 200
    data = r.json()
    assert data["scope"] == "vision"
    assert data["api_key_configured"] is True  # наследуется от chat


# ==================== Проверка соединения ====================
def test_ai_connection_test_success(
    client: TestClient, admin_id: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    class FakeProvider:
        def __init__(self) -> None:
            self.closed = False

        async def chat(self, messages, *, model, temperature, max_tokens):  # type: ignore[no-untyped-def]
            from app.services.ai.base import AIChatResult

            return AIChatResult(content="pong", model=model)

        async def aclose(self) -> None:
            self.closed = True

    monkeypatch.setattr(
        "app.services.admin.service.create_provider", lambda cfg: FakeProvider()
    )
    r = client.post(f"{ADMIN}/ai-settings/chat/test", json={})
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["ok"] is True
    assert data["reply_preview"] == "pong"
    assert data["latency_ms"] >= 0
    assert FAKE_ENV_KEY not in r.text


def test_ai_connection_test_reports_error(
    client: TestClient, admin_id: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.core.exceptions import AIProviderError

    class FailingProvider:
        async def chat(self, *a, **kw):  # type: ignore[no-untyped-def]
            raise AIProviderError("Неверный API-ключ провайдера.")

        async def aclose(self) -> None:
            return None

    monkeypatch.setattr(
        "app.services.admin.service.create_provider", lambda cfg: FailingProvider()
    )
    r = client.post(f"{ADMIN}/ai-settings/chat/test", json={})
    assert r.status_code == 200
    data = r.json()
    assert data["ok"] is False
    assert "ключ" in data["error"].lower()


def test_ai_connection_test_uses_draft_key_without_saving(
    client: TestClient, admin_id: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    captured: dict[str, str] = {}

    def fake_create(config):  # type: ignore[no-untyped-def]
        captured["key"] = config.api_key

        class P:
            async def chat(self, *a, **kw):  # type: ignore[no-untyped-def]
                from app.services.ai.base import AIChatResult

                return AIChatResult(content="ok", model="x")

            async def aclose(self) -> None:
                return None

        return P()

    monkeypatch.setattr("app.services.admin.service.create_provider", fake_create)
    r = client.post(
        f"{ADMIN}/ai-settings/chat/test", json={"api_key": "sk-draft-111222333", "model": "x"}
    )
    assert r.status_code == 200 and r.json()["ok"] is True
    assert captured["key"] == "sk-draft-111222333"
    # Настройки не сохранились
    assert FAKE_ENV_KEY not in r.text
    assert client.get(f"{ADMIN}/ai-settings/chat").json()["source"] == "env"


# ==================== SSRF-валидатор (юнит) ====================
def test_url_guard_allows_public_https() -> None:
    assert ensure_safe_base_url("https://api.openai.com/v1/") == "https://api.openai.com/v1"
    assert ensure_safe_base_url("") == ""
    assert ensure_safe_base_url("https://8.8.8.8/v1") == "https://8.8.8.8/v1"


@pytest.mark.parametrize(
    "url",
    [
        "http://localhost:1234",
        "http://127.0.0.1",
        "http://[::1]/v1",
        "http://192.168.1.10/v1",
        "http://172.16.0.1/v1",
        "http://metadata.google.internal/computeMetadata/v1",
        "http://0.0.0.0/v1",
        "http://10.1.2.3/v1",
        "file:///etc/passwd",
        "https://user:secret@example.com",
    ],
)
def test_url_guard_blocks_internal(url: str) -> None:
    from app.core.exceptions import ValidationAppError

    with pytest.raises(ValidationAppError):
        ensure_safe_base_url(url)


# ======================= Лимиты =======================
def test_limits_round_trip(client: TestClient, admin_id: int) -> None:
    r = client.get(f"{ADMIN}/limits")
    assert r.status_code == 200
    assert r.json()["ai_daily_limit"] == settings.AI_DAILY_LIMIT_PER_USER

    r = client.put(
        f"{ADMIN}/limits",
        json={"ai_daily_limit": 500, "ai_hourly_limit": 50, "auth_rate_limit": 20},
    )
    assert r.status_code == 200, r.text
    assert r.json()["ai_daily_limit"] == 500
    assert client.get(f"{ADMIN}/limits").json()["ai_hourly_limit"] == 50


def test_limits_reject_hourly_above_daily(client: TestClient, admin_id: int) -> None:
    r = client.put(
        f"{ADMIN}/limits",
        json={"ai_daily_limit": 10, "ai_hourly_limit": 20, "auth_rate_limit": 5},
    )
    assert r.status_code == 422


# ==================== Пользователи и блокировки ====================
def test_list_and_block_user(client: TestClient, admin_id: int) -> None:
    other_id = make_user(client, "blocked@example.com")
    login(client, "admin@example.com")
    r = client.get(f"{ADMIN}/users")
    assert r.status_code == 200
    data = r.json()
    assert data["total"] == 2
    assert any(u["email"] == "blocked@example.com" for u in data["items"])

    r = client.post(f"{ADMIN}/users/{other_id}/block", json={"is_blocked": True})
    assert r.status_code == 200, r.text
    assert r.json()["is_blocked"] is True


def test_admin_cannot_block_self(client: TestClient, admin_id: int) -> None:
    r = client.post(f"{ADMIN}/users/{admin_id}/block", json={"is_blocked": True})
    assert r.status_code == 422


def test_blocked_user_cannot_use_api(client: TestClient, admin_id: int) -> None:
    other_id = make_user(client, "victim@example.com")
    login(client, "admin@example.com")
    client.post(f"{ADMIN}/users/{other_id}/block", json={"is_blocked": True})
    # Заблокированный не может даже войти
    r = client.post(
        "/api/v1/auth/login",
        json={"email": "victim@example.com", "password": "Parol123"},
        headers=csrf_headers(client),
    )
    assert r.status_code == 403
    assert "заблокирован" in r.json()["detail"].lower()


def test_role_change_and_self_demote_guard(client: TestClient, admin_id: int) -> None:
    other_id = make_user(client, "future@example.com")
    login(client, "admin@example.com")
    r = client.post(f"{ADMIN}/users/{other_id}/role", json={"role": "admin"})
    assert r.status_code == 200
    assert r.json()["role"] == "admin"

    r = client.post(f"{ADMIN}/users/{admin_id}/role", json={"role": "user"})
    assert r.status_code == 422


def test_admin_user_not_found(client: TestClient, admin_id: int) -> None:
    r = client.post(f"{ADMIN}/users/999999/block", json={"is_blocked": True})
    assert r.status_code == 404


# ======================= Объявления =======================
def test_announcement_broadcast(client: TestClient, admin_id: int) -> None:
    make_user(client, "listener@example.com")
    login(client, "admin@example.com")
    r = client.post(
        f"{ADMIN}/announcements",
        json={"title": "Новые темы", "body": "Добавлены тесты по физике.", "link": "/tests"},
    )
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["delivered_to"] == 2
    assert data["is_active"] is True

    # У пользователя появилось уведомление-объявление
    login(client, "listener@example.com")
    notes = client.get("/api/v1/notifications").json()
    assert any(n["title"] == "Новые темы" for n in notes)

    login(client, "admin@example.com")
    listing = client.get(f"{ADMIN}/announcements").json()
    assert len(listing) == 1
    assert listing[0]["title"] == "Новые темы"

    r = client.post(
        f"{ADMIN}/announcements/{data['id']}/active", json={"is_blocked": False}
    )
    assert r.status_code == 200
    assert r.json()["is_active"] is False


def test_announcement_rejects_external_link(client: TestClient, admin_id: int) -> None:
    r = client.post(
        f"{ADMIN}/announcements",
        json={"title": "x", "body": "", "link": "https://evil.example.com"},
    )
    assert r.status_code == 422


def test_announcement_title_required(client: TestClient, admin_id: int) -> None:
    r = client.post(f"{ADMIN}/announcements", json={"title": "", "body": "x"})
    assert r.status_code == 422


# ==================== Подключение по одному ключу ====================
class _FakeProvider:
    """Заглушка провайдера для тестов подключения по ключу."""

    def __init__(self) -> None:
        self.calls = 0

    async def chat(self, messages, *, model, temperature, max_tokens):  # type: ignore[no-untyped-def]
        from app.services.ai.base import AIChatResult

        self.calls += 1
        return AIChatResult(content="pong", model=model)

    async def aclose(self) -> None:
        return None


def test_connect_by_key_detects_groq(
    client: TestClient, admin_id: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Провайдер, адрес и модель определяются по префиксу ключа."""
    fake = _FakeProvider()
    monkeypatch.setattr(
        "app.services.admin.service.create_provider", lambda cfg: fake
    )

    r = client.post(
        f"{ADMIN}/ai-settings/chat/connect",
        json={"api_key": "gsk_testkey1234567890"},
    )
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["ok"] is True
    assert data["provider"] == "openai_compatible"
    assert data["provider_label"] == "Groq"
    assert data["base_url"] == "https://api.groq.com/openai/v1"
    assert data["model"] == "llama-3.3-70b-versatile"
    # ключ сохранён зашифрованным и не утёк в ответ
    assert "gsk_testkey1234567890" not in r.text
    assert data["settings"]["source"] == "db"
    assert data["settings"]["api_key_configured"] is True

    # ключ один — фото-модель настроена тем же действием
    vision = client.get(f"{ADMIN}/ai-settings/vision").json()
    assert vision["source"] == "db"
    assert vision["model"] == "llama-3.2-90b-vision-preview"


def test_connect_by_key_detects_gemini_and_anthropic(
    client: TestClient, admin_id: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        "app.services.admin.service.create_provider", lambda cfg: _FakeProvider()
    )
    gemini = client.post(
        f"{ADMIN}/ai-settings/chat/connect", json={"api_key": "AIzaSyExampleKey123"}
    )
    assert gemini.status_code == 200, gemini.text
    assert gemini.json()["provider"] == "gemini"
    assert gemini.json()["base_url"].startswith("https://generativelanguage")

    anthropic = client.post(
        f"{ADMIN}/ai-settings/chat/connect",
        json={"api_key": "sk-ant-api03-example-key"},
    )
    assert anthropic.status_code == 200, anthropic.text
    assert anthropic.json()["provider"] == "anthropic"


def test_connect_by_key_requires_base_url_for_unknown_prefix(
    client: TestClient, admin_id: int
) -> None:
    """Неизвестный префикс — можно подключить как свой шлюз, но нужен адрес."""
    r = client.post(
        f"{ADMIN}/ai-settings/chat/connect", json={"api_key": "unknown-key-12345"}
    )
    assert r.status_code == 422, r.text
    assert "адрес API" in r.text


class _GatewayProvider(_FakeProvider):
    """Заглушка OpenAI-совместимого шлюза (например, Arena API)."""

    def __init__(self, models: list[str] | None = None) -> None:
        super().__init__()
        self._models = models or ["text-embedding-3-small", "arena-chat-1", "whisper-1"]

    async def list_models(self) -> list[str]:
        return list(self._models)


def test_connect_arena_api_discovers_model(
    client: TestClient, admin_id: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Arena API: ключ arena-…, модель подбирается по списку моделей шлюза."""
    monkeypatch.setattr(
        "app.services.admin.service.create_provider",
        lambda cfg: _GatewayProvider(),
    )
    r = client.post(
        f"{ADMIN}/ai-settings/chat/connect",
        json={"api_key": "arena-secret-key-98765"},
    )
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["ok"] is True
    assert data["provider_label"] == "Arena API"
    # embeddings/whisper отфильтрованы, выбрана чат-модель
    assert data["model"] == "arena-chat-1"
    assert data["settings"]["source"] == "db"
    assert "arena-secret-key-98765" not in r.text


def test_connect_custom_gateway_with_explicit_base_url(
    client: TestClient, admin_id: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Свой шлюз: неизвестный ключ + адрес API + модель из запроса."""
    monkeypatch.setattr(
        "app.services.admin.service.create_provider", lambda cfg: _GatewayProvider()
    )
    r = client.post(
        f"{ADMIN}/ai-settings/chat/connect",
        json={
            "api_key": "custom-key-123456",
            "base_url": "https://gateway.example.com/v1",
            "model": "my-chat-model",
        },
    )
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["ok"] is True
    assert data["provider_label"] == "Свой шлюз (OpenAI-совместимый)"
    assert data["base_url"] == "https://gateway.example.com/v1"
    assert data["model"] == "my-chat-model"


def test_connect_arena_base_url_override(
    client: TestClient, admin_id: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Адрес Arena API можно переопределить (свой регион/прокси)."""
    monkeypatch.setattr(
        "app.services.admin.service.create_provider", lambda cfg: _GatewayProvider()
    )
    r = client.post(
        f"{ADMIN}/ai-settings/chat/connect",
        json={"api_key": "arena-key-123456789", "base_url": "https://eu.arena.example/v1"},
    )
    assert r.status_code == 200, r.text
    assert r.json()["base_url"] == "https://eu.arena.example/v1"


def test_connect_by_key_does_not_save_failed_key(
    client: TestClient, admin_id: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Если тестовый запрос не прошёл — настройки не сохраняются."""

    class FailingProvider(_FakeProvider):
        async def chat(self, *args, **kwargs):  # type: ignore[no-untyped-def]
            raise RuntimeError("invalid api key")

    monkeypatch.setattr(
        "app.services.admin.service.create_provider", lambda cfg: FailingProvider()
    )
    before = client.get(f"{ADMIN}/ai-settings/chat").json()
    r = client.post(
        f"{ADMIN}/ai-settings/chat/connect", json={"api_key": "sk-or-v1-badkey"}
    )
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["ok"] is False
    assert "invalid api key" in (data["error"] or "")
    after = client.get(f"{ADMIN}/ai-settings/chat").json()
    assert after["source"] == before["source"]
    assert after["model"] == before["model"]
