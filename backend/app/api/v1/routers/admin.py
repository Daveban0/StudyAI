"""Эндпоинты админ-панели (только роль admin).

Все ответы маскируют секреты: ключи ИИ в открытом виде не отдаются никогда.
"""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Query

from app.api.dependencies import CurrentAdmin, DbDep
from app.schemas.admin import (
    AdminOverviewOut,
    AdminUserOut,
    AdminUsersOut,
    AIConnectOut,
    AIKeyIn,
    AISettingsIn,
    AISettingsOut,
    AITestIn,
    AITestOut,
    AnnouncementIn,
    AnnouncementOut,
    BlockIn,
    LimitsIn,
    LimitsOut,
    RoleIn,
)
from app.services.admin import AdminService

router = APIRouter(prefix="/admin", tags=["admin"])

Scope = Literal["chat", "vision"]


# ============================ Настройки ИИ ============================
@router.get(
    "/ai-settings/{scope}",
    response_model=AISettingsOut,
    summary="Настройки AI-провайдера (ключ маскируется)",
)
async def get_ai_settings(scope: Scope, _: CurrentAdmin, db: DbDep) -> AISettingsOut:
    return await AdminService(db).get_ai_settings(scope)


@router.put(
    "/ai-settings/{scope}",
    response_model=AISettingsOut,
    summary="Сохранить настройки провайдера в БД",
)
async def save_ai_settings(
    scope: Scope, payload: AISettingsIn, _: CurrentAdmin, db: DbDep
) -> AISettingsOut:
    return await AdminService(db).save_ai_settings(scope, payload)


@router.post(
    "/ai-settings/{scope}/connect",
    response_model=AIConnectOut,
    summary="Подключить ИИ по одному API-ключу (провайдер и модель — авто)",
)
async def connect_ai(
    scope: Scope, payload: AIKeyIn, _: CurrentAdmin, db: DbDep
) -> AIConnectOut:
    return await AdminService(db).connect_with_key(scope, payload)


@router.post(
    "/ai-settings/{scope}/reset",
    response_model=AISettingsOut,
    summary="Сбросить настройки к значениям .env",
)
async def reset_ai_settings(
    scope: Scope, _: CurrentAdmin, db: DbDep
) -> AISettingsOut:
    return await AdminService(db).reset_ai_settings(scope)


@router.post(
    "/ai-settings/{scope}/test",
    response_model=AITestOut,
    summary="Проверить реальное соединение с провайдером",
)
async def test_ai_settings(
    scope: Scope, _: CurrentAdmin, db: DbDep, payload: AITestIn | None = None
) -> AITestOut:
    return await AdminService(db).test_ai(scope, payload)


@router.get(
    "/ai-settings/{scope}/models",
    response_model=list[str],
    summary="Список моделей у провайдера (если поддерживается)",
)
async def list_models(scope: Scope, _: CurrentAdmin, db: DbDep) -> list[str]:
    return await AdminService(db).list_provider_models(scope)


# ============================== Лимиты ==============================
@router.get("/limits", response_model=LimitsOut, summary="Лимиты ИИ и входов")
async def get_limits(_: CurrentAdmin, db: DbDep) -> LimitsOut:
    return await AdminService(db).get_limits()


@router.put("/limits", response_model=LimitsOut, summary="Обновить лимиты")
async def save_limits(
    payload: LimitsIn, admin: CurrentAdmin, db: DbDep
) -> LimitsOut:
    return await AdminService(db).save_limits(payload, admin.id)


# =========================== Пользователи ===========================
@router.get("/users", response_model=AdminUsersOut, summary="Список пользователей")
async def list_users(
    _: CurrentAdmin,
    db: DbDep,
    search: str | None = Query(default=None, max_length=100),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> AdminUsersOut:
    return await AdminService(db).list_users(
        search=search, page=page, page_size=page_size
    )


@router.post(
    "/users/{user_id}/block",
    response_model=AdminUserOut,
    summary="Заблокировать/разблокировать пользователя",
)
async def block_user(
    user_id: int, payload: BlockIn, admin: CurrentAdmin, db: DbDep
) -> AdminUserOut:
    return await AdminService(db).set_blocked(admin.id, user_id, payload.is_blocked)


@router.post(
    "/users/{user_id}/role",
    response_model=AdminUserOut,
    summary="Изменить роль пользователя",
)
async def set_role(
    user_id: int, payload: RoleIn, admin: CurrentAdmin, db: DbDep
) -> AdminUserOut:
    return await AdminService(db).set_role(admin.id, user_id, payload.role)


# ============================ Объявления ============================
@router.get(
    "/announcements",
    response_model=list[AnnouncementOut],
    summary="Последние объявления",
)
async def list_announcements(_: CurrentAdmin, db: DbDep) -> list[AnnouncementOut]:
    return await AdminService(db).list_announcements()


@router.post(
    "/announcements",
    response_model=AnnouncementOut,
    summary="Отправить объявление всем пользователям",
)
async def create_announcement(
    payload: AnnouncementIn, admin: CurrentAdmin, db: DbDep
) -> AnnouncementOut:
    return await AdminService(db).create_announcement(admin.id, payload)


@router.post(
    "/announcements/{announcement_id}/active",
    response_model=AnnouncementOut,
    summary="Включить/выключить объявление",
)
async def set_announcement_active(
    announcement_id: int, payload: BlockIn, _: CurrentAdmin, db: DbDep
) -> AnnouncementOut:
    return await AdminService(db).set_announcement_active(
        announcement_id, payload.is_blocked
    )


# ============================== Обзор ==============================
@router.get("/overview", response_model=AdminOverviewOut, summary="Обзор системы")
async def overview(_: CurrentAdmin, db: DbDep) -> AdminOverviewOut:
    return await AdminService(db).overview()
