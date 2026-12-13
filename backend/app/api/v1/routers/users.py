"""Эндпоинты профиля: онбординг, настройки, предметы, удаление аккаунта."""
from __future__ import annotations

from fastapi import APIRouter, Response, status

from app.api.dependencies import CurrentUser, DbDep
from app.core.security import clear_auth_cookies
from app.schemas.users import (
    DeleteAccountIn,
    OnboardingIn,
    ProfileOut,
    ProfileUpdateIn,
    SubjectsIn,
)
from app.services.users import UserService

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/me/profile", response_model=ProfileOut, summary="Мой профиль")
async def get_profile(user: CurrentUser, db: DbDep) -> ProfileOut:
    return await UserService(db).get_profile(user.id)


@router.post(
    "/me/onboarding",
    response_model=ProfileOut,
    summary="Завершить онбординг",
)
async def onboarding(
    payload: OnboardingIn, user: CurrentUser, db: DbDep
) -> ProfileOut:
    return await UserService(db).complete_onboarding(user, payload)


@router.patch(
    "/me/profile", response_model=ProfileOut, summary="Обновить профиль"
)
async def update_profile(
    payload: ProfileUpdateIn, user: CurrentUser, db: DbDep
) -> ProfileOut:
    return await UserService(db).update_profile(user, payload)


@router.put(
    "/me/subjects",
    response_model=list[str],
    summary="Заменить список предметов",
)
async def replace_subjects(
    payload: SubjectsIn, user: CurrentUser, db: DbDep
) -> list[str]:
    return await UserService(db).replace_subjects(user, payload)


@router.delete(
    "/me",
    status_code=status.HTTP_200_OK,
    summary="Удалить аккаунт со всеми данными",
)
async def delete_account(
    payload: DeleteAccountIn,
    response: Response,
    user: CurrentUser,
    db: DbDep,
) -> dict[str, str]:
    await UserService(db).delete_account(user, payload.password)
    clear_auth_cookies(response)
    return {"message": "Аккаунт и все связанные данные удалены."}
