"""Админ-панель: настройки ИИ, лимиты, пользователи, объявления, обзор.

Правила:
- ключ ИИ шифруется (Fernet) перед записью в БД и никогда не возвращается;
- в ответах только маска и флаг «настроен»;
- значения из БД приоритетнее .env, сброс возвращает use_env=True;
- пользователи и объявления проверяются на существование (без утечек ID).
"""
from __future__ import annotations

import logging
import time
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select

from app.core.config import settings as app_settings
from app.core.encryption import encrypt_value, mask_secret
from app.core.exceptions import NotFoundError, ValidationAppError
from app.core.redis import ping_redis
from app.database.models import (
    Announcement,
    Note,
    Notification,
    TestResult,
    UsageStatistic,
    User,
)
from app.database.session import ping_database
from app.database.repositories import (
    AIProviderSettingRepository,
    AnnouncementRepository,
    ErrorLogRepository,
    SystemSettingRepository,
    UserRepository,
)
from app.schemas.admin import (
    AdminOverviewOut,
    AIConnectOut,
    AIKeyIn,
    AdminUserOut,
    AdminUsersOut,
    AISettingsIn,
    AISettingsOut,
    AITestIn,
    AITestOut,
    AnnouncementIn,
    AnnouncementOut,
    LimitsIn,
    LimitsOut,
)
from app.services.ai import AIConfig, create_provider, get_ai_config
from app.services.ai.presets import SUPPORTED_HINT, detect_preset
from app.services.ai.base import AIMessage
from app.services.scheduler.jobs import scheduler
from app.utils.url_guard import ensure_safe_base_url

logger = logging.getLogger(__name__)

ENV_KEYS = ("provider", "base_url", "model", "api_key", "timeout", "temperature",
            "max_tokens")


def _env_view(scope: str) -> dict[str, str | bool | float | int]:
    """Настройки из .env в безопасном виде (ключ только маской)."""
    if scope == "chat":
        return {
            "provider": app_settings.AI_PROVIDER,
            "base_url": app_settings.AI_BASE_URL,
            "model": app_settings.AI_CHAT_MODEL,
            "api_key_masked": mask_secret(app_settings.ai_api_key_value),
            "timeout": app_settings.AI_TIMEOUT,
            "temperature": app_settings.AI_TEMPERATURE,
            "max_tokens": app_settings.AI_MAX_TOKENS,
        }
    return {
        "provider": app_settings.vision_provider,
        "base_url": app_settings.vision_base_url,
        "model": app_settings.vision_model or "",
        "api_key_masked": mask_secret(app_settings.vision_api_key_value),
        "timeout": app_settings.AI_TIMEOUT,
        "temperature": app_settings.AI_TEMPERATURE,
        "max_tokens": app_settings.AI_MAX_TOKENS,
    }


class AdminService:
    def __init__(self, session) -> None:  # type: ignore[no-untyped-def]
        self.session = session
        self.settings = SystemSettingRepository(session)
        self.ai_settings = AIProviderSettingRepository(session)
        self.users = UserRepository(session)
        self.announcements = AnnouncementRepository(session)
        self.errors = ErrorLogRepository(session)

    # ===================== Настройки ИИ =====================
    async def get_ai_settings(self, scope: str) -> AISettingsOut:
        row = await self.ai_settings.get_by_scope(scope)
        config = await get_ai_config(self.session, scope)  # type: ignore[arg-type]
        use_env = row is None or row.use_env
        masked = mask_secret(config.api_key) or None
        return AISettingsOut(
            scope=scope,  # type: ignore[arg-type]
            use_env=use_env,
            provider=config.provider,
            base_url=config.base_url,
            model=config.model or "",
            api_key_configured=bool(config.api_key),
            api_key_masked=masked,
            timeout=config.timeout,
            temperature=config.temperature,
            max_tokens=config.max_tokens,
            extra_headers=config.extra_headers,
            updated_at=None if row is None else row.updated_at,
            source="env" if use_env else "db",
            env=_env_view(scope),
        )

    async def save_ai_settings(self, scope: str, payload: AISettingsIn) -> AISettingsOut:
        model = payload.model.strip()
        if not model:
            raise ValidationAppError("Укажите модель (model).")
        base_url = ensure_safe_base_url(payload.base_url)

        existing = await self.ai_settings.get_by_scope(scope)
        values: dict = {
            "use_env": False,
            "provider": payload.provider,
            "base_url": base_url or None,
            "model": model,
            "timeout": payload.timeout,
            "temperature": payload.temperature,
            "max_tokens": payload.max_tokens,
            "extra_headers": payload.extra_headers or None,
        }
        new_key = (payload.api_key or "").strip()
        if new_key:
            try:
                values["api_key_encrypted"] = encrypt_value(new_key)
            except Exception:  # noqa: BLE001 — EncryptionNotConfigured
                raise ValidationAppError(
                    "ENCRYPTION_KEY не настроен на сервере: сохранить ключ ИИ "
                    "в БД невозможно. Задайте ENCRYPTION_KEY в .env и перезапустите."
                ) from None
        elif existing is None or not existing.api_key_encrypted:
            raise ValidationAppError(
                "Укажите API-ключ: он ещё не сохранён и не задан в .env."
            )

        await self.ai_settings.upsert(scope, values)
        await self.session.commit()
        logger.info("Админ обновил настройки ИИ scope=%s", scope)
        return await self.get_ai_settings(scope)

    async def connect_with_key(self, scope: str, payload: AIKeyIn) -> AIConnectOut:
        """Подключить ИИ по одному API-ключу.

        Провайдер, адрес API и модели определяются по префиксу ключа.
        Сначала делаем реальный тестовый запрос — и только если он удался,
        сохраняем настройки (для чата и для фото сразу, ключ один).
        """
        key = payload.api_key.strip()
        preset = detect_preset(key)
        if preset is None:
            raise ValidationAppError(
                "Не удалось определить провайдера по ключу. Поддерживаются: "
                f"{SUPPORTED_HINT}. Другой провайдер можно настроить вручную "
                "в расширенных настройках."
            )

        base_url = ensure_safe_base_url(preset.base_url)
        chat_model = preset.chat_model
        vision_model = preset.vision_model or preset.chat_model

        config = AIConfig(
            provider=preset.provider,
            api_key=key,
            base_url=base_url,
            model=chat_model,
            temperature=0.0,
            max_tokens=16,
            timeout=app_settings.AI_TIMEOUT,
        )
        provider = create_provider(config)
        started = time.perf_counter()
        ok = True
        error: str | None = None
        try:
            await provider.chat(
                [AIMessage(role="user", content="Ответь одним словом: pong")],
                model=chat_model,
                temperature=0.0,
                max_tokens=16,
            )
        except Exception as exc:  # noqa: BLE001 — текст ошибки показываем админу
            ok = False
            error = (getattr(exc, "message", None) or str(exc) or exc.__class__.__name__)[:500]
            logger.warning("Подключение ИИ по ключу не удалось: %s", error)
        finally:
            await provider.aclose()
        latency = int((time.perf_counter() - started) * 1000)

        if ok:
            try:
                encrypted = encrypt_value(key)
            except Exception:  # noqa: BLE001 — EncryptionNotConfigured
                raise ValidationAppError(
                    "ENCRYPTION_KEY не настроен на сервере: сохранить ключ ИИ "
                    "в БД невозможно. Задайте ENCRYPTION_KEY в .env и перезапустите."
                ) from None
            common = {
                "use_env": False,
                "provider": preset.provider,
                "base_url": base_url,
                "api_key_encrypted": encrypted,
                "timeout": app_settings.AI_TIMEOUT,
                "temperature": app_settings.AI_TEMPERATURE,
                "max_tokens": app_settings.AI_MAX_TOKENS,
            }
            await self.ai_settings.upsert(scope, {**common, "model": chat_model})
            if scope == "chat":
                await self.ai_settings.upsert("vision", {**common, "model": vision_model})
            else:
                await self.ai_settings.upsert("chat", {**common, "model": chat_model})
            await self.session.commit()
            logger.info(
                "ИИ подключён по ключу: провайдер=%s модель=%s", preset.provider, chat_model
            )

        settings_out = await self.get_ai_settings(scope)
        return AIConnectOut(
            ok=ok,
            provider=preset.provider,
            provider_label=preset.label,
            model=chat_model,
            base_url=base_url,
            latency_ms=latency,
            error=error,
            settings=settings_out,
        )

    async def reset_ai_settings(self, scope: str) -> AISettingsOut:
        await self.ai_settings.reset_to_env(scope)
        await self.session.commit()
        logger.info("Настройки ИИ scope=%s сброшены к .env", scope)
        return await self.get_ai_settings(scope)

    async def _test_config(
        self, scope: str, payload: AITestIn
    ) -> AIConfig:
        """Итоговая конфигурация для проверки: сохранённая + черновик формы."""
        base = await get_ai_config(self.session, scope)  # type: ignore[arg-type]
        api_key = base.api_key
        new_key = (payload.api_key or "").strip()
        if new_key:
            api_key = new_key
        return AIConfig(
            provider=payload.provider or base.provider,
            api_key=api_key,
            base_url=ensure_safe_base_url(payload.base_url or base.base_url or ""),
            model=payload.model or base.model,
            temperature=payload.temperature if payload.temperature is not None else base.temperature,
            max_tokens=payload.max_tokens if payload.max_tokens is not None else base.max_tokens,
            timeout=payload.timeout if payload.timeout is not None else base.timeout,
            extra_headers=payload.extra_headers if payload.extra_headers is not None
            else base.extra_headers,
        )

    async def test_ai(
        self, scope: str, payload: AITestIn | None = None
    ) -> AITestOut:
        """Реальный запрос к провайдеру (без сохранения настроек)."""
        payload = payload or AITestIn()
        config = await self._test_config(scope, payload)
        if not config.model:
            raise ValidationAppError("Укажите модель перед проверкой соединения.")
        if not config.api_key:
            raise ValidationAppError(
                "API-ключ не задан: введите его в форме или в .env."
            )
        provider = create_provider(config)
        started = time.perf_counter()
        try:
            result = await provider.chat(
                [AIMessage(role="user", content="Ответь одним словом: pong")],
                model=config.model,
                temperature=0.0,
                max_tokens=16,
            )
        except Exception as exc:  # noqa: BLE001 — показываем текст ошибки админу
            latency = int((time.perf_counter() - started) * 1000)
            message = getattr(exc, "message", None) or str(exc) or exc.__class__.__name__
            logger.warning("Проверка ИИ (%s) не удалась: %s", scope, message)
            return AITestOut(
                ok=False,
                provider=config.provider,
                model=config.model,
                latency_ms=latency,
                reply_preview="",
                error=message[:500],
            )
        finally:
            await provider.aclose()
        latency = int((time.perf_counter() - started) * 1000)
        return AITestOut(
            ok=True,
            provider=config.provider,
            model=config.model,
            latency_ms=latency,
            reply_preview=(result.content or "")[:200],
        )

    async def list_provider_models(self, scope: str) -> list[str]:
        """Список моделей провайдера, если он поддерживает /models."""
        config = await get_ai_config(self.session, scope)  # type: ignore[arg-type]
        if not config.api_key:
            raise ValidationAppError("API-ключ не задан.")
        provider = create_provider(config)
        try:
            models = await provider.list_models()
        except NotImplementedError:
            return []
        except Exception as exc:  # noqa: BLE001
            message = getattr(exc, "message", None) or str(exc)
            raise ValidationAppError(
                f"Провайдер не вернул список моделей: {message[:200]}"
            ) from None
        finally:
            await provider.aclose()
        return sorted(models)[:200]

    # ===================== Лимиты =====================
    async def get_limits(self) -> LimitsOut:
        daily = int(await self.settings.get("ai_daily_limit", app_settings.AI_DAILY_LIMIT_PER_USER))
        hourly = int(await self.settings.get("ai_hourly_limit", app_settings.AI_HOURLY_LIMIT_PER_USER))
        auth = int(await self.settings.get("auth_rate_limit", app_settings.AUTH_RATE_LIMIT_PER_MINUTE))
        return LimitsOut(
            ai_daily_limit=daily,
            ai_hourly_limit=hourly,
            auth_rate_limit=auth,
            updated_at=await self.settings.get("limits_updated_at"),
        )

    async def save_limits(self, payload: LimitsIn, admin_id: int) -> LimitsOut:
        if payload.ai_hourly_limit > payload.ai_daily_limit:
            raise ValidationAppError(
                "Часовой лимит не может превышать дневной."
            )
        now = datetime.now(timezone.utc)
        await self.settings.set(
            "ai_daily_limit", payload.ai_daily_limit,
            description="Дневной лимит ИИ-запросов на пользователя",
            updated_by=admin_id,
        )
        await self.settings.set(
            "ai_hourly_limit", payload.ai_hourly_limit,
            description="Часовой лимит ИИ-запросов на пользователя",
            updated_by=admin_id,
        )
        await self.settings.set(
            "auth_rate_limit", payload.auth_rate_limit,
            description="Лимит попыток входа/регистрации в минуту",
            updated_by=admin_id,
        )
        await self.settings.set(
            "limits_updated_at", now.isoformat(), updated_by=admin_id
        )
        await self.session.commit()
        logger.info("Админ обновил лимиты: %s", payload.model_dump())
        return LimitsOut(**payload.model_dump(), updated_at=now)

    # ===================== Пользователи =====================
    async def list_users(
        self, *, search: str | None = None, page: int = 1, page_size: int = 20
    ) -> AdminUsersOut:
        page = max(page, 1)
        page_size = min(max(page_size, 1), 100)
        stmt = select(User)
        count_stmt = select(func.count()).select_from(User)
        if search:
            pattern = f"%{search.strip().lower()}%"
            condition = func.lower(User.email).like(pattern) | func.lower(User.name).like(pattern)
            stmt = stmt.where(condition)
            count_stmt = count_stmt.where(condition)
        stmt = stmt.order_by(User.id.desc()).offset((page - 1) * page_size).limit(page_size)
        rows = list((await self.session.execute(stmt)).scalars().all())
        total = int((await self.session.execute(count_stmt)).scalar_one())
        return AdminUsersOut(
            items=[
                AdminUserOut(
                    id=u.id,
                    email=u.email,
                    name=u.name,
                    role=u.role,
                    is_blocked=u.is_blocked,
                    is_onboarded=u.is_onboarded,
                    created_at=u.created_at,
                    last_login_at=u.last_login_at,
                )
                for u in rows
            ],
            total=total,
            page=page,
            page_size=page_size,
        )

    async def _get_user(self, user_id: int) -> User:
        user = await self.users.get_by_id(user_id)
        if user is None:
            raise NotFoundError("Пользователь не найден.")
        return user

    async def set_blocked(self, admin_id: int, user_id: int, blocked: bool) -> AdminUserOut:
        user = await self._get_user(user_id)
        if user.id == admin_id and blocked:
            raise ValidationAppError("Нельзя заблокировать самого себя.")
        await self.users.set_blocked(user_id, blocked)
        await self.session.commit()
        logger.info("Пользователь %s %s администратором %s",
                    user_id, "заблокирован" if blocked else "разблокирован", admin_id)
        user = await self._get_user(user_id)
        return AdminUserOut(
            id=user.id, email=user.email, name=user.name, role=user.role,
            is_blocked=user.is_blocked, is_onboarded=user.is_onboarded,
            created_at=user.created_at, last_login_at=user.last_login_at,
        )

    async def set_role(self, admin_id: int, user_id: int, role: str) -> AdminUserOut:
        user = await self._get_user(user_id)
        if user.id == admin_id and role != "admin":
            raise ValidationAppError("Нельзя снять права администратора с себя.")
        await self.users.set_role(user_id, role)
        await self.session.commit()
        logger.info("Роль пользователя %s изменена на %s (админ %s)", user_id, role, admin_id)
        user = await self._get_user(user_id)
        return AdminUserOut(
            id=user.id, email=user.email, name=user.name, role=user.role,
            is_blocked=user.is_blocked, is_onboarded=user.is_onboarded,
            created_at=user.created_at, last_login_at=user.last_login_at,
        )

    # ===================== Объявления =====================
    async def create_announcement(
        self, admin_id: int, payload: AnnouncementIn
    ) -> AnnouncementOut:
        announcement = await self.announcements.add(
            Announcement(
                title=payload.title.strip(),
                body=payload.body or "",
                link=payload.link,
                created_by=admin_id,
            )
        )
        # Рассылка в колокольчик всем незаблокированным пользователям
        user_ids = list(
            (
                await self.session.execute(
                    select(User.id).where(User.is_blocked.is_(False))
                )
            ).scalars().all()
        )
        for uid in user_ids:
            self.session.add(
                Notification(
                    user_id=uid,
                    title=announcement.title,
                    body=announcement.body,
                    kind="announcement",
                    link=announcement.link,
                )
            )
        await self.session.commit()
        logger.info("Объявление %s отправлено %s пользователям",
                    announcement.id, len(user_ids))
        return self._to_out(announcement, delivered_to=len(user_ids))

    async def list_announcements(self, limit: int = 20) -> list[AnnouncementOut]:
        rows = await self.announcements.list_recent(limit=limit)
        return [self._to_out(a) for a in rows]

    async def set_announcement_active(
        self, announcement_id: int, active: bool
    ) -> AnnouncementOut:
        ok = await self.announcements.set_active(announcement_id, active)
        if not ok:
            raise NotFoundError("Объявление не найдено.")
        await self.session.commit()
        row = await self.announcements.get_by_id(announcement_id)
        if row is None:  # pragma: no cover — удалено параллельно
            raise NotFoundError("Объявление не найдено.")
        return self._to_out(row)

    @staticmethod
    def _to_out(a: Announcement, delivered_to: int = 0) -> AnnouncementOut:
        return AnnouncementOut(
            id=a.id,
            title=a.title,
            body=a.body,
            link=a.link,
            is_active=a.is_active,
            created_at=a.created_at,
            delivered_to=delivered_to,
        )

    # ===================== Обзор / healthcheck =====================
    async def overview(self) -> AdminOverviewOut:
        today = datetime.now(timezone.utc).date()
        users_total = int(
            (await self.session.execute(select(func.count()).select_from(User))).scalar_one()
        )
        since = datetime.now(timezone.utc) - timedelta(days=30)
        users_active = int(
            (
                await self.session.execute(
                    select(func.count()).select_from(User).where(User.last_login_at >= since)
                )
            ).scalar_one()
        )
        users_blocked = int(
            (
                await self.session.execute(
                    select(func.count()).select_from(User).where(User.is_blocked.is_(True))
                )
            ).scalar_one()
        )
        ai_today = int(
            (
                await self.session.execute(
                    select(func.coalesce(func.sum(UsageStatistic.ai_requests), 0)).where(
                        UsageStatistic.date == today
                    )
                )
            ).scalar_one()
        )
        tests_today = int(
            (
                await self.session.execute(
                    select(func.count())
                    .select_from(TestResult)
                    .where(TestResult.created_at >= datetime.combine(today, datetime.min.time(), tzinfo=timezone.utc))
                )
            ).scalar_one()
        )
        notes_total = int(
            (await self.session.execute(select(func.count()).select_from(Note))).scalar_one()
        )
        db_ok = await ping_database()
        redis_ok = await ping_redis()
        try:
            chat_cfg = await get_ai_config(self.session, "chat")
            vision_cfg = await get_ai_config(self.session, "vision")
            chat_ok = chat_cfg.configured
            vision_ok = vision_cfg.configured
        except Exception:  # noqa: BLE001
            chat_ok = vision_ok = False
        entries = await self.errors.recent(limit=5)
        return AdminOverviewOut(
            users_total=users_total,
            users_active_30d=users_active,
            users_blocked=users_blocked,
            ai_requests_today=ai_today,
            tests_today=tests_today,
            notes_total=notes_total,
            database="ok" if db_ok else "error",
            redis="ok" if redis_ok else "error",
            scheduler_running=bool(scheduler.running),
            ai_chat_configured=chat_ok,
            ai_vision_configured=vision_ok,
            recent_errors=[
                {
                    "level": e.level,
                    "error_type": e.error_type,
                    "message": e.message[:300],
                    "path": e.path or "",
                    "created_at": e.created_at.isoformat() if e.created_at else "",
                }
                for e in entries
            ],
        )
