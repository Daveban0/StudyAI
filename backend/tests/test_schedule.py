"""Тесты расписания, напоминаний, уведомлений и задач планировщика."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from app.core.security import CSRF_COOKIE

CSRF_URL = "/api/v1/auth/csrf"
REGISTER_URL = "/api/v1/auth/register"
SCHEDULE_URL = "/api/v1/schedule"
NOTIFICATIONS_URL = "/api/v1/notifications"


def csrf_headers(client: TestClient) -> dict[str, str]:
    client.get(CSRF_URL)
    token = client.cookies.get(CSRF_COOKIE)
    assert token
    return {"X-CSRF-Token": token}


def make_user(client: TestClient, email: str = "sched@example.com") -> None:
    r = client.post(
        REGISTER_URL,
        json={"email": email, "name": "Планировщик", "password": "Parol123"},
        headers=csrf_headers(client),
    )
    assert r.status_code == 201, r.text


def iso(dt: datetime) -> str:
    return dt.isoformat()


# ===================== События =====================
def test_schedule_crud_and_status(client: TestClient) -> None:
    make_user(client)
    now = datetime.now(timezone.utc)

    # Создание с напоминанием
    payload = {
        "title": "Контрольная по алгебре",
        "kind": "deadline",
        "subject": "математика",
        "start_at": iso(now + timedelta(days=2)),
        "end_at": iso(now + timedelta(days=2, hours=1)),
        "notes": "Темы 5–7",
        "reminder_at": iso(now + timedelta(days=2) - timedelta(minutes=30)),
        "reminder_message": "Через 30 минут контрольная!",
    }
    r = client.post(
        SCHEDULE_URL, json=payload, headers=csrf_headers(client)
    )
    assert r.status_code == 201, r.text
    item = r.json()
    assert item["status"] == "planned"
    assert len(item["reminders"]) == 1
    assert item["reminders"][0]["message"] == "Через 30 минут контрольная!"
    item_id = item["id"]

    # Список
    r = client.get(SCHEDULE_URL)
    assert r.status_code == 200
    assert len(r.json()) == 1

    # Отметка «выполнено»
    r = client.patch(
        f"{SCHEDULE_URL}/{item_id}/status",
        json={"is_completed": True},
        headers=csrf_headers(client),
    )
    assert r.status_code == 200
    assert r.json()["status"] == "done"

    # Редактирование
    r = client.patch(
        f"{SCHEDULE_URL}/{item_id}",
        json={"title": "Контрольная (перенесена)"},
        headers=csrf_headers(client),
    )
    assert r.status_code == 200
    assert r.json()["title"] == "Контрольная (перенесена)"

    # Удаление
    r = client.delete(
        f"{SCHEDULE_URL}/{item_id}", headers=csrf_headers(client)
    )
    assert r.status_code == 200
    assert client.get(SCHEDULE_URL).json() == []


def test_missed_status_is_derived(client: TestClient) -> None:
    make_user(client)
    past = datetime.now(timezone.utc) - timedelta(hours=2)
    r = client.post(
        SCHEDULE_URL,
        json={"title": "Вчерашний урок", "start_at": iso(past)},
        headers=csrf_headers(client),
    )
    assert r.json()["status"] == "missed"


def test_schedule_reminder_in_future_only(client: TestClient) -> None:
    make_user(client)
    start = datetime.now(timezone.utc) + timedelta(days=1)
    r = client.post(
        SCHEDULE_URL,
        json={
            "title": "Урок",
            "start_at": iso(start),
            "reminder_at": iso(start + timedelta(hours=1)),  # позже начала
        },
        headers=csrf_headers(client),
    )
    assert r.status_code == 422
    assert "позже начала" in r.json()["detail"]


def test_schedule_idor(client: TestClient) -> None:
    make_user(client, "sched-owner@example.com")
    r = client.post(
        SCHEDULE_URL,
        json={"title": "Моё", "start_at": iso(datetime.now(timezone.utc))},
        headers=csrf_headers(client),
    )
    item_id = r.json()["id"]

    client.cookies.clear()
    make_user(client, "sched-thief@example.com")
    assert (
        client.patch(
            f"{SCHEDULE_URL}/{item_id}/status",
            json={"is_completed": True},
            headers=csrf_headers(client),
        ).status_code
        == 404
    )
    assert (
        client.delete(
            f"{SCHEDULE_URL}/{item_id}", headers=csrf_headers(client)
        ).status_code
        == 404
    )


# ===================== Напоминания =====================
def test_reminder_crud(client: TestClient) -> None:
    make_user(client)
    remind_at = datetime.now(timezone.utc) + timedelta(hours=3)
    r = client.post(
        f"{SCHEDULE_URL}/reminders",
        json={"remind_at": iso(remind_at), "message": "Повтори тему 3"},
        headers=csrf_headers(client),
    )
    assert r.status_code == 201, r.text
    rid = r.json()["id"]

    r = client.get(f"{SCHEDULE_URL}/reminders")
    assert len(r.json()) == 1

    r = client.delete(
        f"{SCHEDULE_URL}/reminders/{rid}", headers=csrf_headers(client)
    )
    assert r.status_code == 200
    assert client.get(f"{SCHEDULE_URL}/reminders").json() == []


# ===================== Уведомления =====================
def test_notifications_flow(client: TestClient) -> None:
    make_user(client, "notif@example.com")
    # Создаём напоминание в прошлом и запускаем задачу планировщика
    remind_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    r = client.post(
        f"{SCHEDULE_URL}/reminders",
        json={"remind_at": iso(remind_at), "message": "Пора заниматься!"},
        headers=csrf_headers(client),
    )
    assert r.status_code == 201

    import asyncio

    from app.services.scheduler.jobs import process_due_work

    created = asyncio.run(process_due_work())
    assert created >= 1

    # Счётчик непрочитанных
    r = client.get(f"{NOTIFICATIONS_URL}/unread-count")
    assert r.json()["count"] >= 1

    # Список
    r = client.get(NOTIFICATIONS_URL)
    notifications = r.json()
    assert len(notifications) >= 1
    assert notifications[0]["kind"] == "reminder"
    nid = notifications[0]["id"]

    # Прочитать одно → счётчик падает
    r = client.post(
        f"{NOTIFICATIONS_URL}/{nid}/read", headers=csrf_headers(client)
    )
    assert r.status_code == 200
    r = client.get(f"{NOTIFICATIONS_URL}/unread-count")
    assert r.json()["count"] == 0

    # Прочитать все
    client.post(
        f"{NOTIFICATIONS_URL}/read-all", headers=csrf_headers(client)
    )


def test_missed_event_notification_dedup(client: TestClient) -> None:
    make_user(client, "missed@example.com")
    past = datetime.now(timezone.utc) - timedelta(hours=1)
    client.post(
        SCHEDULE_URL,
        json={"title": "Забытый урок", "start_at": iso(past)},
        headers=csrf_headers(client),
    )

    import asyncio

    from app.services.scheduler.jobs import process_due_work

    first = asyncio.run(process_due_work())
    second = asyncio.run(process_due_work())  # идемпотентно — без дублей
    assert first >= 1
    assert second == 0

    r = client.get(NOTIFICATIONS_URL)
    missed = [n for n in r.json() if n["title"].startswith("Пропущено")]
    assert len(missed) == 1


def test_scheduler_job_sends_reminder_and_missed(client: TestClient) -> None:
    """Сквозной сценарий: событие в прошлом + напоминание в прошлом."""
    make_user(client, "full-cycle@example.com")
    start = datetime.now(timezone.utc) - timedelta(hours=2)
    r = client.post(
        SCHEDULE_URL,
        json={
            "title": "Экзамен",
            "kind": "deadline",
            "start_at": iso(start),
            "reminder_at": iso(start - timedelta(hours=1)),
            "reminder_message": "Завтра экзамен!",
        },
        headers=csrf_headers(client),
    )
    assert r.status_code == 201

    import asyncio

    from app.services.scheduler.jobs import process_due_work

    asyncio.run(process_due_work())

    r = client.get(NOTIFICATIONS_URL)
    kinds = {n["kind"] for n in r.json()}
    assert "reminder" in kinds
    assert "warning" in kinds  # пропущенное событие

    # Напоминание помечено отправленным
    r = client.get(f"{SCHEDULE_URL}/reminders")
    assert r.json()[0]["is_sent"] is True
