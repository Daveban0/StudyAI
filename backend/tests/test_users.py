"""Тесты профиля: онбординг, настройки, предметы, удаление аккаунта."""
from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.core.security import CSRF_COOKIE, REFRESH_COOKIE
from app.database.models import Note, User

CSRF_URL = "/api/v1/auth/csrf"
REGISTER_URL = "/api/v1/auth/register"
PROFILE_URL = "/api/v1/users/me/profile"
ONBOARDING_URL = "/api/v1/users/me/onboarding"
SUBJECTS_URL = "/api/v1/users/me/subjects"
DELETE_URL = "/api/v1/users/me"


def csrf_headers(client: TestClient) -> dict[str, str]:
    client.get(CSRF_URL)
    token = client.cookies.get(CSRF_COOKIE)
    assert token
    return {"X-CSRF-Token": token}


def make_user(client: TestClient, email: str = "profile@example.com") -> None:
    r = client.post(
        REGISTER_URL,
        json={"email": email, "name": "Анна", "password": "Parol123"},
        headers=csrf_headers(client),
    )
    assert r.status_code == 201, r.text


def onboarding_payload(**overrides) -> dict:
    payload = {
        "name": "Анна",
        "grade": "9 класс",
        "education_level": "старшая школа",
        "subjects": ["математика", "Физика", "математика"],
        "study_goals": "Поступить в вуз на информатику",
        "explanation_format": "подробно с примерами",
        "timezone": "Europe/Moscow",
    }
    payload.update(overrides)
    return payload


# ===================== Онбординг =====================
def test_onboarding_completes_profile(client: TestClient) -> None:
    make_user(client)
    r = client.post(
        ONBOARDING_URL, json=onboarding_payload(), headers=csrf_headers(client)
    )
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["is_onboarded"] is True
    assert data["grade"] == "9 класс"
    assert data["education_level"] == "старшая школа"
    assert data["timezone"] == "Europe/Moscow"
    # Дубликаты предметов схлопнуты и приведены к нижнему регистру
    assert data["subjects"] == ["математика", "физика"]

    # Профиль читается и содержит все поля
    r2 = client.get(PROFILE_URL)
    assert r2.status_code == 200
    assert r2.json()["study_goals"] == "Поступить в вуз на информатику"


def test_onboarding_invalid_timezone_422(client: TestClient) -> None:
    make_user(client)
    r = client.post(
        ONBOARDING_URL,
        json=onboarding_payload(timezone="Mars/Olympus"),
        headers=csrf_headers(client),
    )
    assert r.status_code == 422
    assert "часовой пояс" in r.json()["detail"]


def test_onboarding_invalid_education_level_422(client: TestClient) -> None:
    make_user(client)
    r = client.post(
        ONBOARDING_URL,
        json=onboarding_payload(education_level="джедайская академия"),
        headers=csrf_headers(client),
    )
    assert r.status_code == 422


# ===================== Настройки профиля =====================
def test_patch_profile(client: TestClient) -> None:
    make_user(client)
    client.post(ONBOARDING_URL, json=onboarding_payload(), headers=csrf_headers(client))

    r = client.patch(
        PROFILE_URL,
        json={
            "name": "Аня",
            "grade": "10 класс",
            "timezone": "Asia/Yekaterinburg",
            "theme": "dark",
            "notify_email": True,
        },
        headers=csrf_headers(client),
    )
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["name"] == "Аня"
    assert data["grade"] == "10 класс"
    assert data["timezone"] == "Asia/Yekaterinburg"
    assert data["theme"] == "dark"
    assert data["notify_email"] is True
    # Неизменённые поля сохранены
    assert data["education_level"] == "старшая школа"


def test_patch_profile_empty_name_422(client: TestClient) -> None:
    make_user(client)
    r = client.patch(
        PROFILE_URL, json={"name": "   "}, headers=csrf_headers(client)
    )
    assert r.status_code == 422


# ===================== Предметы =====================
def test_replace_subjects(client: TestClient) -> None:
    make_user(client)
    r = client.put(
        SUBJECTS_URL,
        json={"subjects": ["Химия", "история"], "primary": "Химия"},
        headers=csrf_headers(client),
    )
    assert r.status_code == 200, r.text
    assert r.json() == ["химия", "история"]

    profile = client.get(PROFILE_URL).json()
    assert set(profile["subjects"]) == {"химия", "история"}


# ===================== Удаление аккаунта =====================
async def test_delete_account_requires_correct_password(
    client: TestClient, db
) -> None:
    make_user(client)
    r = client.request(
        "DELETE",
        DELETE_URL,
        json={"password": "NetTakogo1"},
        headers=csrf_headers(client),
    )
    assert r.status_code == 422
    assert "неверный пароль" in r.json()["detail"].lower()
    # Аккаунт жив
    assert client.get(PROFILE_URL).status_code == 200


async def test_delete_account_cascades_all_data(
    client: TestClient, db
) -> None:
    from app.database.session import get_session_factory

    make_user(client)

    # Создаём связанные данные (конспект) и коммитим
    user_row = (
        await db.execute(select(User).where(User.email == "profile@example.com"))
    ).scalar_one()
    db.add(Note(user_id=user_row.id, title="Мой конспект", content="текст"))
    await db.commit()

    r = client.request(
        "DELETE",
        DELETE_URL,
        json={"password": "Parol123"},
        headers=csrf_headers(client),
    )
    assert r.status_code == 200, r.text
    assert "удалены" in r.json()["message"]

    # Куки очищены — сессия мертва
    assert client.get("/api/v1/auth/me").status_code == 401

    # Все данные удалены
    async with get_session_factory()() as session:
        users_count = (
            await session.execute(select(func.count()).select_from(User))
        ).scalar_one()
        notes_count = (
            await session.execute(select(func.count()).select_from(Note))
        ).scalar_one()
        assert users_count == 0
        assert notes_count == 0
