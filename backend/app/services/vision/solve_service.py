"""Сервис решения заданий по фото/PDF/тексту.

Изображения → vision-провайдер; PDF/TXT/MD → текстовая (chat) модель.
Файлы обрабатываются в памяти и не сохраняются.
"""
from __future__ import annotations

import base64
import json
import logging
from collections.abc import AsyncIterator
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings as app_settings
from app.core.exceptions import (
    AppError,
    UnsupportedMediaTypeError,
)
from app.database.models import User
from app.database.repositories import (
    UserSettingsRepository,
    UserSubjectRepository,
)
from app.services.ai.base import AIMessage, ImageAttachment
from app.services.ai.factory import AIConfig, get_ai_config
from app.services.ai.prompts import build_profile_context
from app.services.ai.quota import record_ai_usage
from app.services.ai.tutor_service import sse_event
from app.services.documents import (
    extract_pdf_text,
    extract_text_file,
    validate_and_process_image,
    validate_size,
)

logger = logging.getLogger(__name__)

SOLVE_SYSTEM_PROMPT = (
    "Ты — Study AI, репетитор, решающий задания по загруженным материалам.\n"
    "Ответ строи ТОЛЬКО по этим разделам:\n"
    "1. «Предмет: ...» — определи предмет задания.\n"
    "2. «Условие: ...» — выпиши распознанное условие (для фото — то, что "
    "удалось прочитать; для PDF/текста — ключевое условие).\n"
    "3. «Решение:» — подробное пошаговое решение, каждый шаг поясняй, "
    "формулы в LaTeX ($...$), происхождение каждого числа объясняй.\n"
    "4. «Итог: ...» — чётко выдели итоговый ответ (для арифметики — строка "
    "вида «Итог: 12 + 30 = 42»).\n"
    "Если фото размытое, обрезанное или условие не читается — вежливо попроси "
    "загрузить более чёткое изображение и перечисли, какие именно части не "
    "читаются. Ничего не додумывай и не выдавай неизвестное за известное."
)


def _sse(payload: dict[str, Any]) -> str:
    return sse_event(payload)


class SolveService:
    def __init__(self, session: AsyncSession, user: User) -> None:
        self.session = session
        self.user = user

    # ---------------- статус для UI ----------------
    async def vision_status(self) -> dict[str, Any]:
        cfg = await get_ai_config(self.session, "vision")
        return {
            "configured": cfg.configured,
            "provider": cfg.provider,
            "model": cfg.model,
            "message": (
                "Разбор фото настроен."
                if cfg.configured
                else (
                    "Разбор фото не настроен администратором: загрузка "
                    "PDF/TXT/MD доступна, фото — нет."
                )
            ),
        }

    # ---------------- подготовка входных данных ----------------
    async def _profile_prompt_part(self) -> str:
        settings = await UserSettingsRepository(self.session).get_by_user(
            self.user.id
        )
        subjects = await UserSubjectRepository(self.session).list_for_user(
            self.user.id
        )
        ctx = build_profile_context(
            name=self.user.name,
            grade=settings.grade if settings else None,
            education_level=settings.education_level if settings else None,
            subjects=[s.name for s in subjects],
            study_goals=settings.study_goals if settings else None,
            explanation_format=settings.explanation_format if settings else None,
        )
        return f"\n\nПрофиль ученика:\n{ctx}" if ctx else ""

    def prepare_payload(
        self, filename: str, content_type: str | None, data: bytes
    ) -> tuple[str, str, ImageAttachment | None]:
        """Валидация и извлечение. Возвращает (kind, text, image).

        kind: 'image' | 'document'
        """
        validate_size(len(data), app_settings.UPLOAD_MAX_BYTES)
        name = (filename or "").lower()

        if name.endswith((".jpg", ".jpeg", ".png", ".webp")) or (
            content_type and content_type.startswith("image/")
        ):
            processed, mime = validate_and_process_image(data)
            b64 = base64.b64encode(processed).decode("ascii")
            return "image", "", ImageAttachment(data_b64=b64, mime_type=mime)

        if name.endswith(".pdf") or content_type == "application/pdf":
            return "document", extract_pdf_text(data), None

        if name.endswith((".txt", ".md")) or content_type in (
            "text/plain",
            "text/markdown",
        ):
            return "document", extract_text_file(data, filename), None

        raise UnsupportedMediaTypeError(
            "Поддерживаются изображения (JPG, PNG, WEBP), PDF, TXT и MD. "
            f"Файл «{filename or 'без имени'}» не поддерживается."
        )

    # ---------------- генерация ответа (SSE) ----------------
    async def stream_solve(
        self,
        *,
        kind: str,
        text: str,
        image: ImageAttachment | None,
        subject: str | None,
        config: "AIConfig",
    ) -> AsyncIterator[dict[str, Any]]:
        """Потоковое решение. Preflight (квоты, конфиг) — в роутере."""
        from app.services.ai.factory import AIConfig, create_provider

        system = SOLVE_SYSTEM_PROMPT + await self._profile_prompt_part()
        if subject:
            system += f"\nПредмет задания (подсказка ученика): {subject}."

        user_content = text if kind == "document" else "Реши задание на фото."
        messages = [
            AIMessage(role="system", content=system),
            AIMessage(role="user", content=user_content),
        ]

        provider = create_provider(config)
        parts: list[str] = []
        try:
            async for delta in provider.stream(
                messages,
                model=config.model or "",
                temperature=config.temperature,
                max_tokens=config.max_tokens,
                images=[image] if image else None,
            ):
                parts.append(delta)
                yield _sse({"type": "delta", "text": delta})

            full = "".join(parts)
            yield _sse(
                {
                    "type": "done",
                    "message": {
                        "id": 0,
                        "role": "assistant",
                        "content": full,
                        "model_name": config.model,
                    },
                }
            )
            await record_ai_usage(
                self.session, self.user.id, feature="solve"
            )
        except AppError as exc:
            yield _sse({"type": "error", "detail": exc.message})
        except Exception:  # noqa: BLE001
            logger.exception("Неожиданная ошибка решения задания")
            yield _sse(
                {
                    "type": "error",
                    "detail": "Внутренняя ошибка при обработке задания.",
                }
            )
        finally:
            await provider.aclose()
