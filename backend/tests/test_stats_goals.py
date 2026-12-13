"""Тесты статистики, целей и учёта времени обучения."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from fastapi.testclient import TestClient

from app.core.security import CSRF_COOKIE

CSRF_URL = "/api/v1/auth/csrf"
REGISTER_URL = "/api/v1/auth/register"
STATS_URL = "/api/v1/stats/summary"
GOALS_URL = "/api/v1/goals"
STUDY_URL = "/api/v1/study-sessions"


def csrf_headers(client: TestClient) -> dict[str, str]:
    client.get(CSRF_URL)
    token = client.cookies.get(CSRF_COOKIE)
    assert token
    return {"X-CSRF-Token": token}


def make_user(client: TestClient, email: str = "stats@example.com") -> int:
    r = client.post(
        REGISTER_URL,
        json={"email": email, "name": "Статист", "password": "Parol123"},
        headers=csrf_headers(client),
    )
    assert r.status_code == 201, r.text
    return int(r.json()["user"]["id"])


def seed_usage(db, user_id: int, day: date, **kwargs) -> None:  # type: ignore[no-untyped-def]
    """Прямая вставка дневной статистики (fixture db из conftest)."""
    import asyncio

    from app.database.models import UsageStatistic

    async def _seed() -> None:
        row = UsageStatistic(
            user_id=user_id,
            date=day,
            study_seconds=kwargs.get("study_seconds", 0),
            ai_requests=kwargs.get("ai_requests", 0),
            ai_tokens=0,
            tests_passed=kwargs.get("tests_passed", 0),
            tasks_solved=kwargs.get("tasks_solved", 0),
            notes_created=kwargs.get("notes_created", 0),
        )
        db.add(row)
        await db.commit()

    # db — async-сессия из conftest; тест синхронный → выполняем через маркер
    loop = asyncio.get_event_loop_policy().new_event_loop()
    try:
        loop.run_until_complete(_seed())
    finally:
        loop.close()


# ===================== Статистика =====================
def test_note_creation_counts_in_stats(client: TestClient) -> None:
    make_user(client)
    r = client.post(
        "/api/v1/notes",
        json={"title": "Теорема Пифагора", "content": "a² + b² = c²"},
        headers=csrf_headers(client),
    )
    assert r.status_code == 201, r.text
    data = client.get(STATS_URL).json()
    assert data["total_notes"] == 1
    assert data["activity"][-1]["notes_created"] == 1


def test_stats_summary_empty(client: TestClient) -> None:
    make_user(client)
    r = client.get(STATS_URL)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["total_ai_requests"] == 0
    assert data["streak_days"] == 0
    assert len(data["activity"]) == 14
    assert data["activity"][-1]["date"]  # есть даты
    assert data["comparison"]  # 3 метрики


def test_stats_summary_with_data(client: TestClient, db) -> None:  # type: ignore[no-untyped-def]
    user_id = make_user(client)

    today = datetime.now(timezone.utc).date()
    seed_usage(
        db,
        user_id,
        today,
        ai_requests=10,
        tests_passed=3,
        study_seconds=3600,
        notes_created=2,
    )
    seed_usage(db, user_id, today - timedelta(days=1), ai_requests=5)

    r = client.get(STATS_URL)
    data = r.json()
    assert data["total_ai_requests"] == 15
    assert data["total_tests"] == 3
    assert data["total_study_minutes"] == 60
    assert data["streak_days"] == 2  # сегодня + вчера
    # График: сегодняшний день ненулевой
    assert data["activity"][-1]["ai_requests"] == 10
    # Сравнение периодов
    metrics = {m["metric"]: m for m in data["comparison"]}
    assert metrics["ai_requests"]["current"] >= 10


# ===================== Цели =====================
def test_goals_crud_and_progress(client: TestClient) -> None:
    make_user(client)

    # Создание
    r = client.post(
        GOALS_URL,
        json={
            "title": "Решить 20 задач",
            "description": "По алгебре за неделю",
            "target_value": 20,
            "unit": "задач",
            "deadline": str(date.today() + timedelta(days=7)),
        },
        headers=csrf_headers(client),
    )
    assert r.status_code == 201, r.text
    goal = r.json()
    assert goal["progress_percent"] == 0.0
    assert goal["status"] == "active"
    gid = goal["id"]

    # Прогресс
    r = client.post(
        f"{GOALS_URL}/{gid}/progress",
        json={"delta": 5},
        headers=csrf_headers(client),
    )
    assert r.status_code == 200
    assert r.json()["current_value"] == 5
    assert r.json()["progress_percent"] == 25.0

    # Достижение цели → done
    r = client.post(
        f"{GOALS_URL}/{gid}/progress",
        json={"delta": 15},
        headers=csrf_headers(client),
    )
    assert r.json()["status"] == "done"
    assert r.json()["progress_percent"] == 100.0

    # Прогресс по завершённой цели запрещён
    r = client.post(
        f"{GOALS_URL}/{gid}/progress",
        json={"delta": 1},
        headers=csrf_headers(client),
    )
    assert r.status_code == 422

    # Удаление
    r = client.delete(f"{GOALS_URL}/{gid}", headers=csrf_headers(client))
    assert r.status_code == 200
    assert client.get(GOALS_URL).json() == []


def test_goal_overdue_derived(client: TestClient) -> None:
    make_user(client)
    r = client.post(
        GOALS_URL,
        json={
            "title": "Просроченная цель",
            "target_value": 5,
            "deadline": str(date.today() - timedelta(days=1)),
        },
        headers=csrf_headers(client),
    )
    assert r.json()["is_overdue"] is True


def test_goal_idor(client: TestClient) -> None:
    make_user(client, "goal-owner@example.com")
    r = client.post(
        GOALS_URL,
        json={"title": "Моя цель", "target_value": 3},
        headers=csrf_headers(client),
    )
    gid = r.json()["id"]

    client.cookies.clear()
    make_user(client, "goal-thief@example.com")
    assert (
        client.post(
            f"{GOALS_URL}/{gid}/progress",
            json={"delta": 1},
            headers=csrf_headers(client),
        ).status_code
        == 404
    )
    assert (
        client.delete(f"{GOALS_URL}/{gid}", headers=csrf_headers(client)).status_code
        == 404
    )


# ===================== Учёт времени =====================
def test_study_session_lifecycle(client: TestClient) -> None:
    make_user(client)

    # Старт
    r = client.post(f"{STUDY_URL}/start", headers=csrf_headers(client))
    assert r.status_code == 200, r.text
    assert r.json()["state"] == "active"

    # Повторный старт возвращает ту же открытую сессию
    r2 = client.post(f"{STUDY_URL}/start", headers=csrf_headers(client))
    assert r2.json()["session_id"] == r.json()["session_id"]

    # Ping
    r = client.post(f"{STUDY_URL}/ping", headers=csrf_headers(client))
    assert r.status_code == 200
    assert r.json()["state"] == "active"

    # Сегодняшние секунды доступны
    r = client.get(f"{STUDY_URL}/today")
    assert r.status_code == 200
    assert "seconds" in r.json()

    # Стоп
    r = client.post(f"{STUDY_URL}/stop", headers=csrf_headers(client))
    assert r.status_code == 200
    assert r.json()["state"] == "stopped"
    # Повторный стоп — без ошибки
    r = client.post(f"{STUDY_URL}/stop", headers=csrf_headers(client))
    assert r.status_code == 200
