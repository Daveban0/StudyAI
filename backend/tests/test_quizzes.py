"""Тесты тестов: генерация (валидация JSON), попытки, разбор, IDOR."""
from __future__ import annotations

import json
from typing import AsyncIterator

from fastapi.testclient import TestClient

from app.core.security import CSRF_COOKIE
from app.services.ai.base import AIChatResult, BaseAIProvider

CSRF_URL = "/api/v1/auth/csrf"
REGISTER_URL = "/api/v1/auth/register"
QUIZZES_URL = "/api/v1/quizzes"

VALID_QUIZ = {
    "version": 1,
    "questions": [
        {
            "type": "choice",
            "id": "q1",
            "question": "Сколько будет 2 + 2?",
            "options": ["3", "4", "5", "6"],
            "correct": 1,
            "explanation": "2 + 2 = 4 — это сложение двух двоек.",
        },
        {
            "type": "choice",
            "id": "q2",
            "question": "Чему равен 10 − 3?",
            "options": ["5", "6", "7", "8"],
            "correct": 2,
            "explanation": "10 − 3 = 7.",
        },
        {
            "type": "text",
            "id": "q3",
            "question": "В каком году началась Вторая мировая война?",
            "correct": "1939",
            "explanation": "1 сентября 1939 года — нападение на Польшу.",
        },
    ],
}


def csrf_headers(client: TestClient) -> dict[str, str]:
    client.get(CSRF_URL)
    token = client.cookies.get(CSRF_COOKIE)
    assert token
    return {"X-CSRF-Token": token}


def make_user(client: TestClient, email: str = "quiz@example.com") -> None:
    r = client.post(
        REGISTER_URL,
        json={"email": email, "name": "Тестовик", "password": "Parol123"},
        headers=csrf_headers(client),
    )
    assert r.status_code == 201, r.text


class FakeQuizProvider(BaseAIProvider):
    """Возвращает валидный JSON теста (иногда — с markdown-обёрткой)."""

    response: str = ""

    async def chat(self, messages, *, model, temperature=0.7, max_tokens=2048,
                   images=None) -> AIChatResult:  # type: ignore[override]
        return AIChatResult(content=self.response, model=model)

    async def stream(self, messages, *, model, temperature=0.7, max_tokens=2048,
                     images=None) -> AsyncIterator[str]:  # type: ignore[override]
        yield "unused"

    async def aclose(self) -> None:
        pass


def patch_provider(monkeypatch, response: str) -> None:
    import app.services.quizzes.service as quizzes_service

    provider = FakeQuizProvider(api_key="x")
    provider.response = response
    monkeypatch.setattr(
        quizzes_service, "create_provider", lambda cfg: provider
    )


# ===================== Генерация =====================
def test_generate_quiz_validates_ai_json(
    client: TestClient, monkeypatch
) -> None:
    patch_provider(monkeypatch, json.dumps(VALID_QUIZ, ensure_ascii=False))
    make_user(client)
    r = client.post(
        f"{QUIZZES_URL}/generate",
        json={
            "subject": "математика",
            "topic": "сложение и вычитание",
            "difficulty": "easy",
            "question_count": 3,
        },
        headers=csrf_headers(client),
    )
    assert r.status_code == 201, r.text
    data = r.json()
    assert data["question_count"] == 3
    assert "сложение" in data["title"].lower()

    # Вопросы доступны для прохождения
    r = client.get(f"{QUIZZES_URL}/{data['id']}")
    assert r.status_code == 200
    detail = r.json()
    assert len(detail["questions"]) == 3
    assert detail["questions"][0]["type"] == "choice"


def test_generate_strips_markdown_wrapper(
    client: TestClient, monkeypatch
) -> None:
    wrapped = "```json\n" + json.dumps(VALID_QUIZ) + "\n```"
    patch_provider(monkeypatch, wrapped)
    make_user(client)
    r = client.post(
        f"{QUIZZES_URL}/generate",
        json={"subject": "история", "topic": "вторая мировая война"},
        headers=csrf_headers(client),
    )
    assert r.status_code == 201, r.text


def test_generate_rejects_invalid_ai_json(
    client: TestClient, monkeypatch
) -> None:
    patch_provider(monkeypatch, "Это не JSON вовсе, а просто текст модели.")
    make_user(client)
    r = client.post(
        f"{QUIZZES_URL}/generate",
        json={"subject": "математика", "topic": "деление"},
        headers=csrf_headers(client),
    )
    assert r.status_code == 502
    assert "некорректный" in r.json()["detail"]


def test_generate_rejects_wrong_schema(client: TestClient, monkeypatch) -> None:
    # JSON есть, но нет questions / лишнее поле correct как строка
    bad = {"version": 1, "questions": [{"type": "choice", "id": "q1",
           "question": "?", "options": ["a", "b"], "correct": "yes",
           "explanation": "e"}]}
    patch_provider(monkeypatch, json.dumps(bad))
    make_user(client)
    r = client.post(
        f"{QUIZZES_URL}/generate",
        json={"subject": "математика", "topic": "упрощение"},
        headers=csrf_headers(client),
    )
    assert r.status_code == 502


def test_generate_requires_ai_config(client: TestClient, monkeypatch) -> None:
    from app.core.config import settings

    monkeypatch.setattr(settings, "AI_CHAT_MODEL", "")
    monkeypatch.setattr(settings, "AI_API_KEY", None)
    make_user(client)
    r = client.post(
        f"{QUIZZES_URL}/generate",
        json={"subject": "математика", "topic": "деление"},
        headers=csrf_headers(client),
    )
    assert r.status_code == 503


def test_templates_endpoint(client: TestClient) -> None:
    make_user(client)
    r = client.get(f"{QUIZZES_URL}/templates")
    assert r.status_code == 200
    data = r.json()
    assert len(data) >= 6
    assert all({"id", "name", "subject"} <= set(t) for t in data)


# ===================== Попытки и разбор =====================
def make_quiz(client: TestClient, monkeypatch) -> int:
    patch_provider(monkeypatch, json.dumps(VALID_QUIZ, ensure_ascii=False))
    r = client.post(
        f"{QUIZZES_URL}/generate",
        json={"subject": "математика", "topic": "сложение"},
        headers=csrf_headers(client),
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_attempt_scoring_and_review(
    client: TestClient, monkeypatch
) -> None:
    make_user(client)
    quiz_id = make_quiz(client, monkeypatch)

    r = client.post(
        f"{QUIZZES_URL}/{quiz_id}/attempts",
        json={"answers": {"q1": 1, "q2": 0, "q3": "1939"}},
        headers=csrf_headers(client),
    )
    assert r.status_code == 201, r.text
    attempt = r.json()
    assert attempt["score"] == 2  # q2 ошибся
    assert attempt["total"] == 3

    review = {q["id"]: q for q in attempt["review"]}
    assert review["q1"]["correct"] is True
    assert review["q2"]["correct"] is False
    assert review["q2"]["correct_answer"] == 2
    assert review["q2"]["explanation"]  # разбор с объяснением
    assert review["q3"]["correct"] is True

    # Статистика учитывает попытку: тест + решённые задания
    stats = client.get("/api/v1/stats/summary").json()
    assert stats["total_tests"] == 1
    assert stats["total_tasks_solved"] == 2
    assert stats["activity"][-1]["tests_passed"] == 1


def test_attempt_text_answer_normalization(
    client: TestClient, monkeypatch
) -> None:
    make_user(client)
    quiz_id = make_quiz(client, monkeypatch)
    # «1939.» с точкой и другим регистром — должно засчитаться
    r = client.post(
        f"{QUIZZES_URL}/{quiz_id}/attempts",
        json={"answers": {"q1": 1, "q2": 1, "q3": "  1939. "}},
        headers=csrf_headers(client),
    )
    assert r.json()["score"] == 2


def test_attempt_history_and_error_review(
    client: TestClient, monkeypatch
) -> None:
    make_user(client)
    quiz_id = make_quiz(client, monkeypatch)
    r = client.post(
        f"{QUIZZES_URL}/{quiz_id}/attempts",
        json={"answers": {"q1": 0, "q2": 0, "q3": "нет"}},
        headers=csrf_headers(client),
    )
    attempt_id = r.json()["id"]

    # История попыток
    r = client.get(f"{QUIZZES_URL}/{quiz_id}/attempts")
    assert r.status_code == 200
    assert len(r.json()) == 1
    assert r.json()[0]["score"] == 0

    # Режим разбора ошибок: полный разбор по attempt_id
    r = client.get(f"{QUIZZES_URL}/attempts/{attempt_id}")
    assert r.status_code == 200
    data = r.json()
    assert all(not q["correct"] for q in data["review"])
    assert all(q["explanation"] for q in data["review"])


# ===================== IDOR =====================
def test_quiz_idor(client: TestClient, monkeypatch) -> None:
    make_user(client, "quiz-owner@example.com")
    quiz_id = make_quiz(client, monkeypatch)

    client.cookies.clear()
    make_user(client, "quiz-thief@example.com")
    assert client.get(f"{QUIZZES_URL}/{quiz_id}").status_code == 404
    assert (
        client.post(
            f"{QUIZZES_URL}/{quiz_id}/attempts",
            json={"answers": {}},
            headers=csrf_headers(client),
        ).status_code
        == 404
    )
    assert client.delete(
        f"{QUIZZES_URL}/{quiz_id}", headers=csrf_headers(client)
    ).status_code == 404


def test_delete_quiz_removes_it(
    client: TestClient, monkeypatch
) -> None:
    make_user(client)
    quiz_id = make_quiz(client, monkeypatch)
    r = client.delete(
        f"{QUIZZES_URL}/{quiz_id}", headers=csrf_headers(client)
    )
    assert r.status_code == 200
    assert client.get(f"{QUIZZES_URL}/{quiz_id}").status_code == 404
