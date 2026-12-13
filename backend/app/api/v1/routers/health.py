"""Healthcheck: состояние Backend, PostgreSQL, Redis и конфигурации ИИ.

Никогда не возвращает секреты — только факты «настроен/не настроен».
"""
from __future__ import annotations

import logging

from fastapi import APIRouter, status
from fastapi.responses import JSONResponse

from app.core.config import APP_VERSION, settings
from app.core.redis import ping_redis
from app.database.session import ping_database
from app.schemas.common import AIStatus, HealthResponse

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/health", response_model=HealthResponse, summary="Healthcheck")
async def health() -> JSONResponse:
    db_ok = await ping_database()
    redis_ok = await ping_redis()

    ai_status = AIStatus(
        provider=settings.AI_PROVIDER,
        chat_model_configured=settings.chat_configured,
        vision_provider=settings.vision_provider,
        vision_model_configured=settings.vision_configured,
        api_key_configured=bool(settings.ai_api_key_value),
    )

    overall = "ok" if (db_ok and redis_ok) else "degraded"
    payload = HealthResponse(
        status=overall,
        app=settings.APP_NAME,
        version=APP_VERSION,
        environment=settings.ENVIRONMENT,
        database="ok" if db_ok else "error",
        redis="ok" if redis_ok else "error",
        ai=ai_status,
    )
    # health всегда 200 (оркестраторы смотрят на поле status),
    # но при недоступной БД/Redis отдаём 503, чтобы мониторинг среагировал
    code = (
        status.HTTP_200_OK
        if overall == "ok"
        else status.HTTP_503_SERVICE_UNAVAILABLE
    )
    return JSONResponse(status_code=code, content=payload.model_dump())
