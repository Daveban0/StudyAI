"""Точка входа FastAPI-приложения Study AI.

Слои: api (routers) → services → repositories → models.
Здесь — только HTTP-каркас: middleware, обработчики ошибок, роутеры.
"""
from __future__ import annotations

import logging
import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1.router import api_router
from app.core.config import APP_VERSION, settings
from app.core.exceptions import AppError
from app.core.logging import redact, setup_logging
from app.core.security import (
    CSRF_COOKIE,
    CSRF_HEADER,
    csrf_tokens_match,
    generate_csrf_token,
    set_csrf_cookie,
)
from app.database.session import dispose_engine

logger = logging.getLogger("app")

SECURITY_HEADERS: dict[str, str] = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "geolocation=(), microphone=(), camera=()",
}


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Старт/остановка: логирование, пул соединений."""
    setup_logging(settings.LOG_LEVEL)
    logger.info(
        "Study AI backend запущен (env=%s, version=%s)",
        settings.ENVIRONMENT,
        APP_VERSION,
    )
    # Первый администратор (INITIAL_ADMIN_*) — один раз, если админов нет
    from app.services.admin.bootstrap import ensure_initial_admin

    try:
        await ensure_initial_admin()
    except Exception:  # noqa: BLE001 — старт не должен падать из-за bootstrap
        logger.exception("Не удалось создать первого администратора")

    # Планировщик: напоминания и пропущенные события (состояние в БД)
    from app.services.scheduler import start_scheduler, stop_scheduler

    start_scheduler()
    yield
    logger.info("Остановка Study AI backend…")
    stop_scheduler()
    await dispose_engine()


def create_app() -> FastAPI:
    """Фабрика приложения (удобно для тестов)."""
    app = FastAPI(
        title=settings.APP_NAME,
        version=APP_VERSION,
        description=(
            "Бесплатный умный онлайн-репетитор. Все запросы к ИИ выполняются "
            "через backend; API-ключи на frontend не передаются."
        ),
        lifespan=lifespan,
        docs_url="/api/docs" if not settings.is_production else None,
        redoc_url=None,
        openapi_url="/api/openapi.json" if not settings.is_production else None,
    )

    # ---------- CSRF (double-submit cookie) + request ID + timing + headers ----------
    # ВАЖНО: этот middleware регистрируется ДО CORS, чтобы CORS оказался
    # снаружи и оборачивал ответы (в т.ч. ошибки CSRF) своими заголовками.
    @app.middleware("http")
    async def security_and_context(request: Request, call_next: Any) -> Any:
        request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:16]
        request.state.request_id = request_id

        # Проверка CSRF для небезопасных методов API (double-submit cookie).
        # Исключение — клиенты в bearer-режиме (X-Auth-Mode: bearer):
        # такой заголовок нельзя выставить cross-site HTML-формой, а браузер
        # не прикладывает его сам, поэтому CSRF-атака невозможна.
        bearer_mode = (
            request.headers.get("X-Auth-Mode", "").strip().lower() == "bearer"
        )
        if (
            request.method in ("POST", "PUT", "PATCH", "DELETE")
            and request.url.path.startswith(settings.API_V1_PREFIX)
            and not bearer_mode
        ):
            cookie_val = request.cookies.get(CSRF_COOKIE)
            header_val = request.headers.get(CSRF_HEADER)
            if not csrf_tokens_match(cookie_val, header_val):
                logger.warning(
                    "CSRF-проверка не пройдена | %s %s | rid=%s",
                    request.method,
                    request.url.path,
                    request_id,
                )
                return JSONResponse(
                    status_code=403,
                    content={
                        "detail": "Недействительный CSRF-токен. Обновите страницу.",
                        "code": "csrf_failed",
                    },
                    headers={"X-Request-ID": request_id},
                )

        started = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            duration_ms = (time.perf_counter() - started) * 1000
            logger.exception(
                "Необработанная ошибка | %s %s | %.1fms | rid=%s",
                request.method,
                request.url.path,
                duration_ms,
                request_id,
            )
            raise
        duration_ms = (time.perf_counter() - started) * 1000
        for header, value in SECURITY_HEADERS.items():
            response.headers.setdefault(header, value)
        response.headers["X-Request-ID"] = request_id

        # Выдаём CSRF-куку, если её ещё нет (для всех ответов API)
        if CSRF_COOKIE not in request.cookies:
            already_set = any(
                name.lower() == b"set-cookie" and CSRF_COOKIE.encode() in value
                for name, value in response.raw_headers
            )
            if not already_set:
                set_csrf_cookie(response, generate_csrf_token())

        logger.info(
            "%s %s -> %s | %.1fms | rid=%s",
            request.method,
            request.url.path,
            response.status_code,
            duration_ms,
            request_id,
        )
        return response

    # ---------- CORS (строгая настройка, внешний слой) ----------
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,  # HttpOnly-cookies с JWT
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=[
            "Content-Type",
            "X-CSRF-Token",
            "X-Request-ID",
            # Резервный режим без cookie (iframe-превью, блокировка cookie)
            "Authorization",
            "X-Auth-Mode",
        ],
        expose_headers=["X-Request-ID"],
        max_age=600,
    )

    # ---------- Единая обработка ошибок ----------
    @app.exception_handler(AppError)
    async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
        """Безопасные сообщения об ошибках приложения (без stack trace)."""
        logger.warning(
            "AppError [%s] %s %s: %s",
            exc.code,
            request.method,
            request.url.path,
            redact(exc.message),
        )
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.message, "code": exc.code},
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        """Ошибки валидации Pydantic → понятное сообщение."""
        errors = exc.errors()
        first = errors[0] if errors else {}
        field = ".".join(str(p) for p in first.get("loc", []) if p != "body")
        message = first.get("msg", "Некорректные данные запроса.")
        if field:
            message = f"Поле «{field}»: {message}"
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content={"detail": message, "code": "validation_error"},
        )

    @app.exception_handler(Exception)
    async def unhandled_error_handler(request: Request, exc: Exception) -> JSONResponse:
        """Любая необработанная ошибка: 500 без утечки внутренних деталей."""
        logger.exception(
            "Необработанная ошибка | %s %s | rid=%s",
            request.method,
            request.url.path,
            getattr(request.state, "request_id", "-"),
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "detail": "Внутренняя ошибка сервера. Попробуйте позже.",
                "code": "internal_error",
            },
        )

    # ---------- Корень и роутеры ----------
    @app.get("/", include_in_schema=False)
    async def root() -> dict[str, str]:
        return {
            "name": settings.APP_NAME,
            "version": APP_VERSION,
            "docs": "/api/docs" if not settings.is_production else "disabled",
            "health": "/api/v1/health",
        }

    app.include_router(api_router, prefix=settings.API_V1_PREFIX)
    return app


app = create_app()
