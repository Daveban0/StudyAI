"""Сервис ИИ-репетитора: диалоги, потоковые ответы, квоты, проверка арифметики."""
from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import AsyncIterator
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError, NotFoundError
from app.database.models import ChatMessage, ChatSession, User
from app.database.repositories import (
    UserSettingsRepository,
    UserSubjectRepository,
)
from app.database.repositories.chats import (
    ChatMessageRepository,
    ChatSessionRepository,
)
from app.services.ai.base import AIMessage, BaseAIProvider
from app.services.ai.factory import get_ai_config
from app.services.ai.math_check import verify_result_lines
from app.services.ai.prompts import build_profile_context, build_system_prompt
from app.services.ai.quota import check_and_count_ai_request, record_ai_usage

logger = logging.getLogger(__name__)

HISTORY_LIMIT = 20  # контекстное окно (экономия токенов)


def sse_event(payload: dict[str, Any]) -> str:
    """Форматирование события SSE (data: {...}\\n\\n)."""
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


class TutorService:
    """Бизнес-логика чата: сессии, сообщения, генерация ответа."""

    def __init__(self, session: AsyncSession, user: User) -> None:
        self.session = session
        self.user = user
        self.sessions = ChatSessionRepository(session)
        self.messages = ChatMessageRepository(session)

    # ================= сессии =================
    async def list_sessions(
        self, subject: str | None = None
    ) -> list[tuple[ChatSession, int]]:
        return await self.sessions.list_for_user(self.user.id, subject=subject)

    async def create_session(
        self, *, title: str | None, subject: str | None, mode: str | None
    ) -> ChatSession:
        return await self.sessions.create(
            self.user.id,
            title=title or "Новый диалог",
            subject=subject,
            mode=mode,
        )

    async def _owned(self, session_id: int) -> ChatSession:
        entity = await self.sessions.get_owned(session_id, self.user.id)
        if entity is None:
            raise NotFoundError("Диалог не найден.")
        return entity

    async def update_session(self, session_id: int, **fields: Any) -> ChatSession:
        entity = await self._owned(session_id)
        await self.sessions.touch(entity, **fields)
        return entity

    async def delete_session(self, session_id: int) -> None:
        entity = await self._owned(session_id)
        await self.session.delete(entity)
        await self.session.flush()

    async def list_messages(self, session_id: int) -> list[ChatMessage]:
        await self._owned(session_id)
        return list(await self.messages.list_for_session(session_id))

    async def clear_messages(self, session_id: int) -> int:
        await self._owned(session_id)
        return await self.messages.clear_for_session(session_id)

    # ================= профиль для промпта =================
    async def _system_prompt(self, mode: str, subject: str | None) -> str:
        settings = await UserSettingsRepository(self.session).get_by_user(
            self.user.id
        )
        subjects = await UserSubjectRepository(self.session).list_for_user(
            self.user.id
        )
        profile_ctx = build_profile_context(
            name=self.user.name,
            grade=settings.grade if settings else None,
            education_level=settings.education_level if settings else None,
            subjects=[s.name for s in subjects],
            study_goals=settings.study_goals if settings else None,
            explanation_format=settings.explanation_format if settings else None,
        )
        return build_system_prompt(
            mode, subject=subject, profile_context=profile_ctx
        )

    # ================= отправка сообщения (SSE) =================
    async def stream_reply(
        self,
        session_id: int,
        content: str,
        mode: str,
        subject: str | None,
        *,
        provider: BaseAIProvider,
        model: str,
        temperature: float,
        max_tokens: int,
    ) -> AsyncIterator[dict[str, Any]]:
        """Генерирует ответ ИИ потоком.

        События:
          {"type":"delta","text":...}
          {"type":"math_warning","detail":...}
          {"type":"done","message":{...}}
          {"type":"error","detail":...}
        """
        chat_session = await self._owned(session_id)

        # Сохраняем сообщение пользователя
        await self.messages.add_message(
            session_id,
            self.user.id,
            role="user",
            content=content,
        )
        # Автоназвание диалога по первому сообщению
        if chat_session.title in ("Новый диалог", "", None):
            chat_session.title = content.strip()[:60] + (
                "…" if len(content.strip()) > 60 else ""
            )
            await self.session.flush()

        # История (контекстное окно) + system
        system_prompt = await self._system_prompt(mode, subject or chat_session.subject)
        history = await self.messages.recent_for_context(
            session_id, limit=HISTORY_LIMIT
        )
        messages: list[AIMessage] = [AIMessage(role="system", content=system_prompt)]
        for msg in history:
            if msg.role in ("user", "assistant"):
                messages.append(AIMessage(role=msg.role, content=msg.content))
        messages.append(AIMessage(role="user", content=content))

        parts: list[str] = []
        assistant_row: ChatMessage | None = None

        try:
            async for delta in provider.stream(
                messages,
                model=model,
                temperature=temperature,
                max_tokens=max_tokens,
            ):
                parts.append(delta)
                yield {"type": "delta", "text": delta}

            full_text = "".join(parts)
            meta: dict[str, Any] = {}

            # Детерминированная проверка арифметики (sympy, без eval/exec)
            math_warnings = verify_result_lines(full_text)
            if math_warnings:
                meta["math_warnings"] = [
                    {
                        "expression": w.expression,
                        "claimed": w.claimed,
                        "computed": w.computed,
                    }
                    for w in math_warnings
                ]
                yield {
                    "type": "math_warning",
                    "detail": (
                        "Автопроверка нашла расхождение в арифметике: "
                        + "; ".join(
                            f"{w.expression} = {w.computed} (указано {w.claimed})"
                            for w in math_warnings
                        )
                    ),
                }

            assistant_row = await self.messages.add_message(
                session_id,
                self.user.id,
                role="assistant",
                content=full_text,
                model_name=model,
                meta=meta or None,
            )
            await self.session.flush()
            await self.record_usage()

            yield {
                "type": "done",
                "message": {
                    "id": assistant_row.id,
                    "role": "assistant",
                    "content": full_text,
                    "model_name": model,
                    "total_tokens": None,
                    "created_at": assistant_row.created_at.isoformat(),
                },
            }
        except AppError as exc:
            # Понятная ошибка без деталей провайдера
            if parts:
                partial = "".join(parts)
                assistant_row = await self.messages.add_message(
                    session_id,
                    self.user.id,
                    role="assistant",
                    content=partial + "\n\n*[ответ прерван ошибкой]*",
                    model_name=model,
                    meta={"error": True},
                )
                await self.session.flush()
            yield {"type": "error", "detail": exc.message}
        except asyncio.CancelledError:
            # Клиент остановил генерацию — сохраняем частичный ответ
            raise
        except Exception:  # noqa: BLE001
            logger.exception("Неожиданная ошибка генерации ответа ИИ")
            yield {
                "type": "error",
                "detail": "Внутренняя ошибка при генерации ответа. Попробуйте позже.",
            }
        finally:
            # Сохранение частичного ответа при обрыве соединения
            if parts and assistant_row is None:
                try:
                    partial = "".join(parts)
                    await self.messages.add_message(
                        session_id,
                        self.user.id,
                        role="assistant",
                        content=partial,
                        model_name=model,
                        meta={"stopped": True},
                    )
                    await self.session.flush()
                except Exception:  # noqa: BLE001
                    logger.warning("Не удалось сохранить частичный ответ")

    # ================= квоты/учёт =================
    async def check_quota(self) -> None:
        await check_and_count_ai_request(self.session, self.user.id)

    async def record_usage(self, tokens: int = 0) -> None:
        await record_ai_usage(
            self.session, self.user.id, tokens=tokens, feature="chat"
        )

    async def ensure_session(self, session_id: int) -> ChatSession:
        return await self._owned(session_id)
