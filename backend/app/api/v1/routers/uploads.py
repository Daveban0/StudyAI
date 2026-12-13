"""Эндпоинты загрузки и решения заданий: фото, PDF, TXT, MD."""
from __future__ import annotations

import logging

from fastapi import APIRouter, File, Form, UploadFile
from fastapi.responses import StreamingResponse

from app.api.dependencies import CurrentUser, DbDep
from app.core.config import settings as app_settings
from app.core.exceptions import (
    AINotConfiguredError,
    AIVisionNotConfiguredError,
    PayloadTooLargeError,
)
from app.services.ai.factory import get_ai_config
from app.services.ai.quota import check_and_count_ai_request
from app.services.ai.tutor_service import sse_event
from app.services.vision import SolveService

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/uploads", tags=["uploads"])


@router.get("/vision-status", summary="Статус настройки разбора фото")
async def vision_status(user: CurrentUser, db: DbDep) -> dict:
    return await SolveService(db, user).vision_status()


@router.post("/solve", summary="Решить задание по фото/файлу (SSE)")
async def solve(
    user: CurrentUser,
    db: DbDep,
    file: UploadFile = File(...),
    subject: str | None = Form(default=None),
) -> StreamingResponse:
    """Принимает multipart-файл и возвращает потоковый ответ ИИ (SSE).

    Изображения → vision-провайдер; PDF/TXT/MD → текстовая модель.
    Файлы обрабатываются в памяти и не сохраняются на диск.
    """
    service = SolveService(db, user)

    # Чтение с ограничением размера (не держим в памяти больше лимита)
    max_bytes = app_settings.UPLOAD_MAX_BYTES
    data = await file.read(max_bytes + 1)
    await file.close()  # удаляет временные spool-файлы сразу после чтения
    if len(data) > max_bytes:
        raise PayloadTooLargeError(
            f"Файл слишком большой (максимум {max_bytes // (1024 * 1024)} МБ)."
        )

    kind, text, image = service.prepare_payload(
        file.filename or "", file.content_type, data
    )

    # Предварительные проверки ДО старта потока (честные HTTP-ошибки)
    scope = "vision" if kind == "image" else "chat"
    config = await get_ai_config(db, scope)
    if not config.configured:
        if kind == "image":
            raise AIVisionNotConfiguredError()
        raise AINotConfiguredError()
    await check_and_count_ai_request(db, user.id)

    subject_clean = subject.strip().lower() if subject else None

    async def event_stream():
        try:
            async for event in service.stream_solve(
                kind=kind,
                text=text,
                image=image,
                subject=subject_clean,
                config=config,
            ):
                yield event
        except Exception:  # noqa: BLE001 — финальная страховка потока
            logger.exception("Ошибка потока решения задания")
            yield sse_event(
                {
                    "type": "error",
                    "detail": "Внутренняя ошибка при обработке задания.",
                }
            )

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )
