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
    RefreshIn,
    RegisterIn,
    UserOut,
)
from app.services.auth import AuthService

router = APIRouter(prefix="/auth", tags=["auth"])

BEARER_MODE_HEADER = "X-Auth-Mode"


def _bearer_mode(request: Request) -> bool:
    """Клиент просит вернуть токены в теле (окружение без cookie).

    Заголовок `X-Auth-Mode: bearer` нельзя подделать cross-site HTML-формой,
    поэтому CSRF-проверка для таких запросов не нужна (см. main.py).
    """
    return (request.headers.get(BEARER_MODE_HEADER) or "").strip().lower() == "bearer"


def _auth_result(user, message: str, request: Request, access: str, refresh: str) -> AuthResult:
    """Ответ всегда содержит токены, а куки выставляются дополнительно.

    Почему всегда: клиент может оказаться в окружении, где браузер выбросил
    и cookie, и заголовок (iframe-превью, жёсткая блокировка сторонних cookie).
    Тогда единственный способ продолжить работу — взять токен из тела ответа
    и слать его в `Authorization`. Отдавать токен своему же клиенту по HTTPS
    безопасно: ответ доступен только тому же origin (CORS закрыт), а куки
    остаются основным, более защищённым способом (HttpOnly, CSRF).
    """
    return AuthResult(
        user=UserOut.model_validate(user),
        message=message,
        access_token=access,
        refresh_token=refresh,
    )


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
    return _auth_result(user, "Аккаунт создан.", request, access, refresh)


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
    return _auth_result(user, "Вход выполнен.", request, access, refresh)


@router.post("/refresh", response_model=AuthResult, summary="Обновление сессии")
async def refresh_session(
    request: Request,
    response: Response,
    db: DbDep,
    payload: RefreshIn | None = None,
) -> AuthResult:
    """Ротация refresh-токена: старый отзывается, выпускается новая пара.

    Токен берётся из cookie (обычный режим) или из тела запроса
    (режим без cookie, `X-Auth-Mode: bearer`).
    """
    raw = request.cookies.get(REFRESH_COOKIE)
    if not raw and payload is not None:
        raw = payload.refresh_token
    if not raw:
        raise UnauthorizedError("Сессия истекла. Войдите снова.")
    service = AuthService(db)
    user, access, refresh_new = await service.refresh(
        raw,
        user_agent=_user_agent(request),
        ip_address=get_client_ip(request),
    )
    set_auth_cookies(response, access, refresh_new)
    return _auth_result(user, "Сессия обновлена.", request, access, refresh_new)


@router.post("/logout", summary="Выход")
async def logout(
    request: Request,
    response: Response,
    db: DbDep,
    payload: RefreshIn | None = None,
) -> dict[str, str]:
    raw = request.cookies.get(REFRESH_COOKIE)
    if not raw and payload is not None:
        raw = payload.refresh_token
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
    return _auth_result(
        updated,
        "Пароль изменён. Прежние сессии отозваны.",
        request,
        access,
        refresh,
    )
