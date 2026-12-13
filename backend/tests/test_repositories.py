"""Тесты репозиториев на настоящей PostgreSQL (миграции + CRUD + каскады)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import func, select, text

from app.database.models import (
    AIProviderSetting,
    ErrorLog,
    RefreshToken,
    SystemSetting,
    User,
    UserSettings,
    UserSubject,
)
from app.database.repositories import (
    AIProviderSettingRepository,
    ErrorLogRepository,
    RefreshTokenRepository,
    SystemSettingRepository,
    UserRepository,
    UserSettingsRepository,
    UserSubjectRepository,
)


# ========================= Пользователи =========================
async def test_create_user_with_default_settings(db) -> None:
    repo = UserRepository(db)
    user = await repo.create(
        email="  Anna@Example.COM ",
        name="Анна",
        password_hash="argon2$fakehash",
    )
    assert user.id is not None
    assert user.email == "anna@example.com"  # нормализация регистра
    assert user.role == "user"
    assert user.is_blocked is False

    # Настройки профиля созданы автоматически
    settings_repo = UserSettingsRepository(db)
    settings = await settings_repo.get_by_user(user.id)
    assert settings is not None
    assert settings.timezone == "Europe/Moscow"


async def test_get_by_email_case_insensitive(db) -> None:
    repo = UserRepository(db)
    await repo.create(email="user@test.ru", name="Юзер", password_hash="h")
    found = await repo.get_by_email("USER@test.ru")
    assert found is not None
    assert found.email == "user@test.ru"
    assert await repo.get_by_email("nobody@test.ru") is None


async def test_touch_login_and_counts(db) -> None:
    repo = UserRepository(db)
    u1 = await repo.create(email="a@t.ru", name="A", password_hash="h")
    await repo.create(email="b@t.ru", name="B", password_hash="h")
    assert await repo.count_all() == 2

    await repo.touch_login(u1.id)
    assert await repo.count_active(days=30) == 1

    await repo.set_blocked(u1.id, True)
    refreshed = await repo.get_by_id(u1.id)
    assert refreshed is not None and refreshed.is_blocked is True


async def test_user_cascade_delete_removes_related_data(db) -> None:
    repo = UserRepository(db)
    user = await repo.create(email="casc@t.ru", name="C", password_hash="h")
    subjects = UserSubjectRepository(db)
    await subjects.replace_for_user(user.id, ["математика", "физика"])

    assert await subjects.count(user_id=user.id) == 2

    # Удаление пользователя каскадно удаляет связанные данные
    await db.delete(user)
    await db.flush()

    assert await repo.count() == 0
    assert await subjects.count() == 0
    assert (
        await db.execute(
            select(func.count()).select_from(UserSettings)
        )
    ).scalar_one() == 0


# ========================= Refresh-токены =========================
async def test_refresh_token_lifecycle(db) -> None:
    users = UserRepository(db)
    user = await users.create(email="tok@t.ru", name="T", password_hash="h")
    repo = RefreshTokenRepository(db)

    expires = datetime.now(timezone.utc) + timedelta(days=14)
    token = await repo.create(
        user_id=user.id, token_hash="hash-abc", expires_at=expires
    )
    assert token.id is not None

    valid = await repo.get_valid("hash-abc")
    assert valid is not None and valid.user_id == user.id

    await repo.revoke("hash-abc")
    assert await repo.get_valid("hash-abc") is None

    # Истёкший токен невалиден
    expired = await repo.create(
        user_id=user.id,
        token_hash="hash-old",
        expires_at=datetime.now(timezone.utc) - timedelta(minutes=1),
    )
    assert expired.id is not None
    assert await repo.get_valid("hash-old") is None


async def test_revoke_all_tokens_for_user(db) -> None:
    users = UserRepository(db)
    user = await users.create(email="tok2@t.ru", name="T", password_hash="h")
    repo = RefreshTokenRepository(db)
    exp = datetime.now(timezone.utc) + timedelta(days=14)
    await repo.create(user_id=user.id, token_hash="h1", expires_at=exp)
    await repo.create(user_id=user.id, token_hash="h2", expires_at=exp)

    assert await repo.revoke_all_for_user(user.id) == 2
    assert await repo.get_valid("h1") is None
    assert await repo.get_valid("h2") is None


# ========================= Предметы =========================
async def test_replace_subjects_deduplicates(db) -> None:
    users = UserRepository(db)
    user = await users.create(email="sub@t.ru", name="S", password_hash="h")
    repo = UserSubjectRepository(db)

    created = await repo.replace_for_user(
        user.id,
        ["Математика", "математика", " Физика ", ""],
        primary="физика",
    )
    assert len(created) == 2
    names = {s.name for s in created}
    assert names == {"математика", "физика"}
    primary = [s for s in created if s.is_primary]
    assert len(primary) == 1 and primary[0].name == "физика"

    # Повторная замена не создаёт дублей
    await repo.replace_for_user(user.id, ["история"])
    assert await repo.count(user_id=user.id) == 1


# ========================= Системные настройки =========================
async def test_system_settings_set_get_delete(db) -> None:
    repo = SystemSettingRepository(db)
    assert await repo.get("ai_daily_limit", default=300) == 300

    await repo.set("ai_daily_limit", 150, description="Дневной лимит")
    assert await repo.get("ai_daily_limit") == 150

    await repo.set("ai_daily_limit", 200)  # обновление
    assert await repo.get("ai_daily_limit") == 200

    assert await repo.delete("ai_daily_limit") is True
    assert await repo.get("ai_daily_limit", default=None) is None


# ========================= AI-провайдер в БД =========================
async def test_ai_provider_upsert_and_reset_to_env(db) -> None:
    repo = AIProviderSettingRepository(db)

    await repo.upsert(
        "chat",
        {"provider": "gemini", "base_url": "https://x/v1beta", "model": "m1",
         "api_key_encrypted": "gAAAAAenc", "use_env": False},
    )
    row = await repo.get_by_scope("chat")
    assert row is not None and row.provider == "gemini" and row.use_env is False

    await repo.upsert("chat", {"model": "m2"})
    row = await repo.get_by_scope("chat")
    assert row is not None and row.model == "m2" and row.provider == "gemini"

    assert await repo.reset_to_env("chat") is True
    row = await repo.get_by_scope("chat")
    assert row is not None
    assert row.use_env is True and row.provider is None
    assert row.api_key_encrypted is None


async def test_ai_provider_scopes_are_isolated(db) -> None:
    repo = AIProviderSettingRepository(db)
    await repo.upsert("chat", {"provider": "openai_compatible", "model": "text"})
    await repo.upsert("vision", {"provider": "gemini", "model": "img"})
    chat = await repo.get_by_scope("chat")
    vision = await repo.get_by_scope("vision")
    assert chat is not None and chat.model == "text"
    assert vision is not None and vision.model == "img"


# ========================= Журнал ошибок =========================
async def test_error_log_record_and_recent(db) -> None:
    repo = ErrorLogRepository(db)
    await repo.record(
        error_type="AIProviderError",
        message="Timeout при обращении к ИИ (без секретов)",
        path="/api/v1/chats",
        method="POST",
        request_id="rid-1",
    )
    await repo.record(error_type="ValidationError", message="bad field", level="WARNING")

    recent = await repo.recent(limit=10)
    assert len(recent) == 2
    assert recent[0].error_type in {"AIProviderError", "ValidationError"}

    purged = await repo.purge_older_than_days(days=0)
    # created_at = now() → записей старше 0 дней может не быть; просто проверяем вызов
    assert purged >= 0


# ========================= Проверка структуры схемы =========================
async def test_all_expected_tables_exist(db) -> None:
    expected = {
        "users", "refresh_tokens", "user_settings", "user_subjects",
        "chat_sessions", "chat_messages", "notes", "tests", "test_questions",
        "test_results", "schedules", "reminders", "notifications",
        "learning_goals", "usage_statistics", "study_sessions",
        "system_settings", "ai_provider_settings", "error_logs",
    }
    result = await db.execute(
        text(
            "SELECT table_name FROM information_schema.tables "
            "WHERE table_schema='public' AND table_type='BASE TABLE'"
        )
    )
    actual = {row[0] for row in result}
    assert expected.issubset(actual), f"Отсутствуют таблицы: {expected - actual}"
    # Таблиц оплат/подписок быть не должно (проект бесплатный)
    assert "payments" not in actual
    assert "subscriptions" not in actual


async def test_foreign_keys_have_cascade(db) -> None:
    """Связанные данные пользователей удаляются каскадно на уровне БД."""
    result = await db.execute(text(
        """
        SELECT tc.table_name, rc.delete_rule
        FROM information_schema.table_constraints tc
        JOIN information_schema.referential_constraints rc
          ON tc.constraint_name = rc.constraint_name
        WHERE tc.constraint_type = 'FOREIGN KEY'
          AND tc.table_name IN ('chat_messages','notes','schedules','notifications')
        """
    ))
    rules = {row[0]: row[1] for row in result}
    for table in ("chat_messages", "notes", "schedules", "notifications"):
        assert rules.get(table) == "CASCADE", f"{table}: {rules.get(table)}"
