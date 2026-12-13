"""Тесты чата ИИ-репетитора: сессии, история, SSE-поток, квоты, IDOR."""
from __future__ import annotations

from typing import AsyncIterator

import pytest
from fastapi.testclient import TestClient

from app.core.security import CSRF_COOKIE
from app.services.ai.base import (
    AIChatResult,
    AIMessage,
    BaseAIProvider,
    ImageAttachment,
)

CSRF_URL = "/api/v1/auth/csrf"
REGISTER_URL = "/api/v1/auth/register"
SESSIONS_URL = "/api/v1/chats/sessions"


def csrf_headers(client: TestClient) -> dict[str, str]:
    client.get(CSRF_URL)
    token = client.cookies.get(CSRF_COOKIE)
    assert token
    return {"X-CSRF-Token": token}


def make_user(client: TestClient, email: str, name: str = "Юзер") -> None:
    r = client.post(
        REGISTER_URL,
        json={"email": email, "name": name, "password": "Parol123"},
        headers=csrf_headers(client),
    )
    assert r.status_code == 201, r.text


class FakeProvider(BaseAIProvider):
    """Мок-провайдер: поток из заготовленных фрагментов (без сети)."""

    async def chat(self, messages, *, model, temperature=0.7, max_tokens=2048,
                   images=None) -> AIChatResult:  # type: ignore[override]
        return AIChatResult(content="Готовый ответ", model=model)

    async def stream(self, messages, *, model, temperature=0.7, max_tokens=2048,
                     images=None) -> AsyncIterator[str]:  # type: ignore[override]
        yield "Решаем "
        yield "пошагово… "
        yield "Итог: 2 + 2 = 4"

    async def aclose(self) -> None:  # noqa: D401
        pass


class FailingProvider(FakeProvider):
    async def stream(self, messages, *, model, temperature=0.7, max_tokens=2048,
                     images=None) -> AsyncIterator[str]:  # type: ignore[override]
        from app.core.exceptions import AIProviderError

        raise AIProviderError("ИИ не ответил вовремя. Попробуйте ещё раз.")
        yield  # pragma: no cover — делает функцию генератором


@pytest.fixture()
def fake_ai(monkeypatch: pytest.MonkeyPatch) -> None:
    """Подменяет фабрику провайдеров моком (без обращений к сети)."""
    import app.api.v1.routers.chats as chats_module

    monkeypatch.setattr(
        chats_module, "create_provider", lambda cfg: FakeProvider(api_key="x")
    )


# ======================== Сессии ========================
def test_session_crud(client: TestClient, fake_ai: None) -> None:
    make_user(client, "chat@example.com")

    # Создание
    r = client.post(
        SESSIONS_URL,
        json={"title": "Алгебра", "subject": "математика", "mode": "solve"},
        headers=csrf_headers(client),
    )
    assert r.status_code == 201, r.text
    session_id = r.json()["id"]

    # Список
    r = client.get(SESSIONS_URL)
    assert r.status_code == 200
    items = r.json()
    assert len(items) == 1
    assert items[0]["title"] == "Алгебра"
    assert items[0]["subject"] == "математика"

    # Фильтр по предмету
    r = client.get(f"{SESSIONS_URL}?subject=физика")
    assert r.json() == []

    # Переименование
    r = client.patch(
        f"{SESSIONS_URL}/{session_id}",
        json={"title": "Алгебра — номера"},
        headers=csrf_headers(client),
    )
    assert r.status_code == 200
    assert r.json()["title"] == "Алгебра — номера"

    # Удаление
    r = client.delete(
        f"{SESSIONS_URL}/{session_id}", headers=csrf_headers(client)
    )
    assert r.status_code == 200
    assert client.get(SESSIONS_URL).json() == []


def test_session_not_found(client: TestClient) -> None:
    make_user(client, "chat2@example.com")
    r = client.get(f"{SESSIONS_URL}/999999/messages")
    assert r.status_code == 404


def test_session_idor_between_users(client: TestClient, fake_ai: None) -> None:
    """Чужие диалоги недоступны (защита от IDOR)."""
    make_user(client, "owner@example.com", "Владелец")
    r = client.post(
        SESSIONS_URL, json={"title": "Мой"}, headers=csrf_headers(client)
    )
    owner_session = r.json()["id"]

    # Второй пользователь
    client.cookies.clear()
    make_user(client, "thief@example.com", "Вор")

    assert (
        client.get(f"{SESSIONS_URL}/{owner_session}/messages").status_code == 404
    )
    assert (
        client.delete(
            f"{SESSIONS_URL}/{owner_session}", headers=csrf_headers(client)
        ).status_code
        == 404
    )


# ======================== SSE-ответ ========================
def test_send_message_streams_answer(
    client: TestClient, fake_ai: None, db
) -> None:
    make_user(client, "stream@example.com")
    sid = client.post(
        SESSIONS_URL, json={"title": "Новый"}, headers=csrf_headers(client)
    ).json()["id"]

    r = client.post(
        f"{SESSIONS_URL}/{sid}/messages",
        json={"content": "Реши 2+2", "mode": "solve", "subject": "математика"},
        headers=csrf_headers(client),
    )
    assert r.status_code == 200, r.text
    assert "text/event-stream" in r.headers["content-type"]

    body = r.text
    assert '"type": "delta"' in body
    assert "пошагово" in body
    assert '"type": "done"' in body
    # Проверка арифметики отработала (2+2=4 — корректно, без предупреждений)
    assert "math_warning" not in body

    # Сообщения сохранены в БД
    msgs = client.get(f"{SESSIONS_URL}/{sid}/messages").json()["items"]
    assert len(msgs) == 2
    assert msgs[0]["role"] == "user"
    assert msgs[0]["content"] == "Реши 2+2"
    assert msgs[1]["role"] == "assistant"
    assert "пошагово" in msgs[1]["content"]
    assert msgs[1]["model_name"]  # имя модели записано


def test_send_message_ai_error_event(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    import app.api.v1.routers.chats as chats_module

    monkeypatch.setattr(
        chats_module, "create_provider", lambda cfg: FailingProvider(api_key="x")
    )
    make_user(client, "err@example.com")
    sid = client.post(
        SESSIONS_URL, json={}, headers=csrf_headers(client)
    ).json()["id"]

    r = client.post(
        f"{SESSIONS_URL}/{sid}/messages",
        json={"content": "Привет", "mode": "explain"},
        headers=csrf_headers(client),
    )
    assert r.status_code == 200
    assert '"type": "error"' in r.text
    assert "ИИ не ответил вовремя" in r.text


def test_send_message_unconfigured_ai_returns_503(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.core.config import settings

    make_user(client, "noai@example.com")
    sid = client.post(
        SESSIONS_URL, json={}, headers=csrf_headers(client)
    ).json()["id"]

    monkeypatch.setattr(settings, "AI_CHAT_MODEL", "")
    r = client.post(
        f"{SESSIONS_URL}/{sid}/messages",
        json={"content": "Привет"},
        headers=csrf_headers(client),
    )
    assert r.status_code == 503
    assert "не настроена" in r.json()["detail"]


def test_clear_messages(client: TestClient, fake_ai: None) -> None:
    make_user(client, "clear@example.com")
    sid = client.post(
        SESSIONS_URL, json={}, headers=csrf_headers(client)
    ).json()["id"]
    client.post(
        f"{SESSIONS_URL}/{sid}/messages",
        json={"content": "Вопрос", "mode": "explain"},
        headers=csrf_headers(client),
    )
    assert len(client.get(f"{SESSIONS_URL}/{sid}/messages").json()["items"]) == 2

    r = client.delete(
        f"{SESSIONS_URL}/{sid}/messages", headers=csrf_headers(client)
    )
    assert r.status_code == 200
    assert client.get(f"{SESSIONS_URL}/{sid}/messages").json()["items"] == []


# ======================== Квоты ========================
async def test_daily_quota_via_redis(
    client: TestClient, fake_ai: None, fake_redis, db
) -> None:
    """Лимит из system_settings имеет приоритет; превышение → 429."""
    from app.core.config import settings as app_settings
    from app.database.repositories import SystemSettingRepository

    make_user(client, "quota@example.com")
    sid = client.post(
        SESSIONS_URL, json={}, headers=csrf_headers(client)
    ).json()["id"]

    repo = SystemSettingRepository(db)
    await repo.set("ai_daily_limit", 1)
    await db.commit()

    # Первый запрос — в лимите
    r1 = client.post(
        f"{SESSIONS_URL}/{sid}/messages",
        json={"content": "Раз", "mode": "explain"},
        headers=csrf_headers(client),
    )
    assert r1.status_code == 200

    # Второй — превышение дневного лимита
    r2 = client.post(
        f"{SESSIONS_URL}/{sid}/messages",
        json={"content": "Два", "mode": "explain"},
        headers=csrf_headers(client),
    )
    assert r2.status_code == 429
    assert "лимит" in r2.json()["detail"].lower()
