"""Сервис профиля: онбординг, настройки, предметы, удаление аккаунта.

Профиль собирается явными запросами (без устаревших relationship-коллекций).
"""
from __future__ import annotations

import logging

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import (
    NotFoundError,
    ValidationAppError,
)
from app.core.security import verify_password
from app.database.models import (
    ChatMessage,
    ChatSession,
    LearningGoal,
    Note,
    Notification,
    RefreshToken,
    Reminder,
    Schedule,
    StudySession,
    Test,
    UsageStatistic,
    User,
    UserSettings,
    UserSubject,
)
from app.database.repositories import (
    UserRepository,
    UserSettingsRepository,
    UserSubjectRepository,
)
from app.schemas.users import (
    OnboardingIn,
    ProfileOut,
    ProfileUpdateIn,
    SubjectsIn,
)

logger = logging.getLogger(__name__)


class UserService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.users = UserRepository(session)
        self.settings_repo = UserSettingsRepository(session)
        self.subjects_repo = UserSubjectRepository(session)

    # ---------------- профиль ----------------
    async def _build_profile(self, user_id: int) -> ProfileOut:
        user = await self.users.get_by_id(user_id)
        if user is None:
            raise NotFoundError("Пользователь не найден.")
        settings = await self.settings_repo.get_by_user(user_id)
        subjects = await self.subjects_repo.list_for_user(user_id)
        return ProfileOut(
            id=user.id,
            email=user.email,
            name=user.name,
            role=user.role,
            is_onboarded=user.is_onboarded,
            created_at=user.created_at,
            timezone=settings.timezone if settings else "Europe/Moscow",
            grade=settings.grade if settings else None,
            education_level=settings.education_level if settings else None,
            study_goals=settings.study_goals if settings else None,
            explanation_format=settings.explanation_format if settings else None,
            theme=settings.theme if settings else "light",
            notify_browser=settings.notify_browser if settings else True,
            notify_email=settings.notify_email if settings else False,
            subjects=[s.name for s in subjects],
        )

    async def get_profile(self, user_id: int) -> ProfileOut:
        return await self._build_profile(user_id)

    async def complete_onboarding(
        self, user: User, payload: OnboardingIn
    ) -> ProfileOut:
        """Сохранение профиля при первом входе."""
        settings = await self.settings_repo.get_or_create(user.id)

        if payload.name and payload.name.strip():
            user.name = payload.name.strip()[:50]
        settings.timezone = payload.timezone
        settings.grade = (payload.grade or "").strip()[:32] or None
        settings.education_level = payload.education_level
        settings.study_goals = payload.study_goals
        settings.explanation_format = payload.explanation_format

        if payload.subjects:
            await self.subjects_repo.replace_for_user(
                user.id, payload.subjects, primary=payload.subjects[0]
            )

        user.is_onboarded = True
        await self.session.flush()
        logger.info("Онбординг завершён для пользователя id=%s", user.id)
        return await self._build_profile(user.id)

    async def update_profile(
        self, user: User, payload: ProfileUpdateIn
    ) -> ProfileOut:
        settings = await self.settings_repo.get_or_create(user.id)
        data = payload.model_dump(exclude_unset=True)

        if "name" in data:
            name = (data["name"] or "").strip()
            if not name:
                raise ValidationAppError("Имя не может быть пустым.")
            user.name = name[:50]
        for field in (
            "grade",
            "education_level",
            "study_goals",
            "explanation_format",
            "timezone",
            "theme",
            "notify_browser",
            "notify_email",
        ):
            if field in data:
                value = data[field]
                if field == "grade":
                    value = (value or "").strip()[:32] or None
                setattr(settings, field, value)

        await self.session.flush()
        return await self._build_profile(user.id)

    async def replace_subjects(
        self, user: User, payload: SubjectsIn
    ) -> list[str]:
        created = await self.subjects_repo.replace_for_user(
            user.id, payload.subjects, primary=payload.primary
        )
        return [s.name for s in created]

    # ---------------- удаление аккаунта ----------------
    async def delete_account(self, user: User, password: str) -> None:
        """Полное удаление аккаунта и всех связанных данных (каскадно)."""
        if not verify_password(user.password_hash, password):
            raise ValidationAppError("Неверный пароль. Аккаунт не удалён.")

        user_id = user.id
        # Каскады на уровне БД удалят почти всё; явно чистим таблицы
        # с FK SET NULL и те, где каскад не сработает из-за порядка.
        await self.session.execute(
            delete(RefreshToken).where(RefreshToken.user_id == user_id)
        )
        for model in (
            ChatMessage,
            ChatSession,
            Note,
            Test,
            Schedule,
            Reminder,
            Notification,
            LearningGoal,
            UsageStatistic,
            StudySession,
            UserSubject,
            UserSettings,
        ):
            await self.session.execute(
                delete(model).where(model.user_id == user_id)  # type: ignore[attr-defined]
            )
        await self.session.execute(delete(User).where(User.id == user_id))
        await self.session.flush()
        logger.info("Аккаунт id=%s удалён вместе с данными", user_id)
