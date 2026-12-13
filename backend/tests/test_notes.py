"""Тесты конспектов: CRUD, поиск, IDOR, ИИ-суммаризация, PDF-экспорт."""
from __future__ import annotations

from typing import AsyncIterator

from fastapi.testclient import TestClient

from app.core.security import CSRF_COOKIE
from app.services.ai.base import AIChatResult, BaseAIProvider

CSRF_URL = "/api/v1/auth/csrf"
REGISTER_URL = "/api/v1/auth/register"
NOTES_URL = "/api/v1/notes"


def csrf_headers(client: TestClient) -> dict[str, str]:
    client.get(CSRF_URL)
    token = client.cookies.get(CSRF_COOKIE)
    assert token
    return {"X-CSRF-Token": token}


def make_user(client: TestClient, email: str = "notes@example.com") -> None:
    r = client.post(
        REGISTER_URL,
        json={"email": email, "name": "Конспектист", "password": "Parol123"},
        headers=csrf_headers(client),
    )
    assert r.status_code == 201, r.text


def create_note(client: TestClient, **overrides) -> dict:
    payload = {
        "title": "Тест по физике",
        "content": "## Скорость\n\nv = s / t",
        "subject": "физика",
        **overrides,
    }
    r = client.post(NOTES_URL, json=payload, headers=csrf_headers(client))
    assert r.status_code == 201, r.text
    return r.json()


# ===================== CRUD =====================
def test_note_crud(client: TestClient) -> None:
    make_user(client)

    note = create_note(client)
    assert note["title"] == "Тест по физике"
    assert note["subject"] == "физика"

    # Чтение
    r = client.get(f"{NOTES_URL}/{note['id']}")
    assert r.status_code == 200
    assert "v = s / t" in r.json()["content"]

    # Обновление
    r = client.patch(
        f"{NOTES_URL}/{note['id']}",
        json={"title": "Физика — скорость", "content": "Обновлено"},
        headers=csrf_headers(client),
    )
    assert r.status_code == 200
    assert r.json()["title"] == "Физика — скорость"
    assert r.json()["content"] == "Обновлено"

    # Удаление
    r = client.delete(
        f"{NOTES_URL}/{note['id']}", headers=csrf_headers(client)
    )
    assert r.status_code == 200
    assert client.get(f"{NOTES_URL}/{note['id']}").status_code == 404


def test_note_append_from_chat(client: TestClient) -> None:
    """Сохранение ответа ИИ из чата: append в существующий конспект."""
    make_user(client)
    note = create_note(client)
    r = client.patch(
        f"{NOTES_URL}/{note['id']}",
        json={"content": "\n\nНовый ответ из чата", "append": True},
        headers=csrf_headers(client),
    )
    assert r.status_code == 200
    assert "v = s / t" in r.json()["content"]
    assert "Новый ответ из чата" in r.json()["content"]


# ===================== Поиск и фильтры =====================
def test_search_and_filter(client: TestClient) -> None:
    make_user(client)
    create_note(client, title="Алгебра: формулы", content="Дискриминант D = b²-4ac",
                subject="математика")
    create_note(client, title="Ботаника", content="Фотосинтез происходит в листьях",
                subject="биология")

    # Поиск по содержимому
    r = client.get(f"{NOTES_URL}?search=Дискриминант")
    items = r.json()
    assert len(items) == 1
    assert items[0]["title"] == "Алгебра: формулы"
    assert "Дискриминант" in items[0]["excerpt"]

    # Поиск по заголовку
    r = client.get(f"{NOTES_URL}?search=ботаника")
    assert len(r.json()) == 1

    # Фильтр по предмету
    r = client.get(f"{NOTES_URL}?subject=математика")
    assert len(r.json()) == 1
    assert r.json()[0]["subject"] == "математика"


# ===================== IDOR =====================
def test_note_idor(client: TestClient) -> None:
    make_user(client, "owner-notes@example.com")
    note = create_note(client)

    client.cookies.clear()
    make_user(client, "thief-notes@example.com")
    assert client.get(f"{NOTES_URL}/{note['id']}").status_code == 404
    assert (
        client.patch(
            f"{NOTES_URL}/{note['id']}",
            json={"title": "украдено"},
            headers=csrf_headers(client),
        ).status_code
        == 404
    )
    assert (
        client.delete(
            f"{NOTES_URL}/{note['id']}", headers=csrf_headers(client)
        ).status_code
        == 404
    )


# ===================== ИИ-суммаризация =====================
class FakeSummarizeProvider(BaseAIProvider):
    async def chat(self, messages, *, model, temperature=0.7, max_tokens=2048,
                   images=None) -> AIChatResult:  # type: ignore[override]
        return AIChatResult(
            content="## Ключевые понятия\n\nТема: **сравнение чисел**.",
            model=model,
            total_tokens=42,
        )

    async def stream(self, messages, *, model, temperature=0.7, max_tokens=2048,
                     images=None) -> AsyncIterator[str]:  # type: ignore[override]
        yield "unused"

    async def aclose(self) -> None:
        pass


def test_summarize_creates_brief_note(
    client: TestClient, monkeypatch
) -> None:
    import app.services.notes.service as notes_service

    monkeypatch.setattr(
        notes_service,
        "create_provider",
        lambda cfg: FakeSummarizeProvider(api_key="x"),
    )
    make_user(client)

    long_text = "Сравнение дробей: " + "учимся сравнивать дроби. " * 20
    r = client.post(
        f"{NOTES_URL}/summarize",
        json={"text": long_text},
        headers=csrf_headers(client),
    )
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["title"] == "Ключевые понятия"
    assert "сравнение" in data["content"].lower()


def test_summarize_rejects_short_text(client: TestClient) -> None:
    make_user(client)
    r = client.post(
        f"{NOTES_URL}/summarize",
        json={"text": "коротко"},
        headers=csrf_headers(client),
    )
    assert r.status_code == 422
    assert "короткий" in r.json()["detail"]


# ===================== PDF-экспорт =====================
def test_export_pdf(client: TestClient) -> None:
    make_user(client)
    note = create_note(
        client, title="Конспект с кириллицей", content="# Раздел\n\nПривет, мир!"
    )
    r = client.post(
        f"{NOTES_URL}/{note['id']}/export-pdf", headers=csrf_headers(client)
    )
    assert r.status_code == 200, r.text
    assert r.headers["content-type"] == "application/pdf"
    assert r.content[:5] == b"%PDF-"
    assert len(r.content) > 500


def test_export_pdf_idor(client: TestClient) -> None:
    make_user(client, "pdf-owner@example.com")
    note = create_note(client)
    client.cookies.clear()
    make_user(client, "pdf-thief@example.com")
    r = client.post(
        f"{NOTES_URL}/{note['id']}/export-pdf", headers=csrf_headers(client)
    )
    assert r.status_code == 404
