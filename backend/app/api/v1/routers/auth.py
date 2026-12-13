"""Эндпоинты аутентификации: регистрация, вход, refresh, выход, смена пароля.

Все токены — в HttpOnly-cookie; unsafe-запросы защищены CSRF (double-submit).
"""
from __future__ import annotations

from fastapi import APIRouter, Request, Response, status

from app.api.dependencies import CurrentUser, DbDep
from app.core.exceptions import UnauthorizedError
from app.core.security import (
    CSRF_COOKIE,
    REFRESH_COOKIE,
    clear_auth_cookies,
    generate_csrf_token,
    get_client_ip,
    set_auth_cookies,
    set_csrf_cookie,
)
from app.schemas.auth import (
    AuthResult,
    ChangePasswordIn,
    CsrfOut,
    LoginIn,
    RegisterIn,
    UserOut,
)
from app.services.auth import AuthService

router = APIRouter(prefix="/auth", tags=["auth"])


def _user_agent(request: Request) -> str | None:
    ua = request.headers.get("User-Agent")
    return ua[:255] if ua else None


@router.get("/csrf", response_model=CsrfOut, summary="Получить CSRF-токен")
async def get_csrf(request: Request, response: Response) -> CsrfOut:
    """Выдаёт CSRF-токен (в куке и теле). SPA вызывает перед первой отправкой."""
    token = request.cookies.get(CSRF_COOKIE) or generate_csrf_token()
    set_csrf_cookie(response, token)
    return CsrfOut(token=token)


@router.post(
    "/register",
    response_model=AuthResult,
    status_code=status.HTTP_201_CREATED,
    summary="Регистрация",
)
async def register(
    payload: RegisterIn,
    request: Request,
    response: Response,
    db: DbDep,
) -> AuthResult:
    service = AuthService(db)
    user, access, refresh = await service.register(
        email=payload.email,
        name=payload.name,
        password=payload.password,
        user_agent=_user_agent(request),
        ip_address=get_client_ip(request),
    )
    set_auth_cookies(response, access, refresh)
    return AuthResult(user=UserOut.model_validate(user), message="Аккаунт создан.")


@router.post("/login", response_model=AuthResult, summary="Вход")
async def login(
    payload: LoginIn,
    request: Request,
    response: Response,
    db: DbDep,
) -> AuthResult:
    service = AuthService(db)
    user, access, refresh = await service.login(
        email=payload.email,
        password=payload.password,
        user_agent=_user_agent(request),
        ip_address=get_client_ip(request),
    )
    set_auth_cookies(response, access, refresh)
    return AuthResult(user=UserOut.model_validate(user), message="Вход выполнен.")


@router.post("/refresh", response_model=AuthResult, summary="Обновление сессии")
async def refresh_session(
    request: Request,
    response: Response,
    db: DbDep,
) -> AuthResult:
    """Ротация refresh-токена: старый отзывается, выпускается новая пара."""
    raw = request.cookies.get(REFRESH_COOKIE)
    if not raw:
        raise UnauthorizedError("Сессия истекла. Войдите снова.")
    service = AuthService(db)
    user, access, refresh_new = await service.refresh(
        raw,
        user_agent=_user_agent(request),
        ip_address=get_client_ip(request),
    )
    set_auth_cookies(response, access, refresh_new)
    return AuthResult(user=UserOut.model_validate(user), message="Сессия обновлена.")


@router.post("/logout", summary="Выход")
async def logout(request: Request, response: Response, db: DbDep) -> dict[str, str]:
    raw = request.cookies.get(REFRESH_COOKIE)
    service = AuthService(db)
    await service.logout(raw)
    clear_auth_cookies(response)
    return {"message": "Вы выполнен выход из аккаунта."}


@router.get("/me", response_model=UserOut, summary="Текущий пользователь")
async def me(user: CurrentUser) -> UserOut:
    return UserOut.model_validate(user)


@router.post("/password", response_model=AuthResult, summary="Смена пароля")
async def change_password(
    payload: ChangePasswordIn,
    request: Request,
    response: Response,
    db: DbDep,
    user: CurrentUser,
) -> AuthResult:
    service = AuthService(db)
    updated, access, refresh = await service.change_password(
        user,
        current_password=payload.current_password,
        new_password=payload.new_password,
        user_agent=_user_agent(request),
        ip_address=get_client_ip(request),
    )
    set_auth_cookies(response, access, refresh)
    return AuthResult(
        user=UserOut.model_validate(updated),
        message="Пароль изменён. Прежние сессии отозваны.",
    )
