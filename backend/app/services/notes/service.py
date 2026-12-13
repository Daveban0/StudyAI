"""Сервис конспектов: CRUD, поиск, суммаризация ИИ, подготовка к PDF."""
from __future__ import annotations

import logging
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError, NotFoundError, ValidationAppError
from app.database.models import Note, User
from app.database.repositories import NoteRepository
from app.services.ai.base import AIMessage
from app.services.ai.factory import create_provider, get_ai_config
from app.services.ai.quota import check_and_count_ai_request
from app.services.stats.daily import bump_usage

logger = logging.getLogger(__name__)

SUMMARIZE_PROMPT = (
    "Составь краткий конспект из переданного текста на русском языке.\n"
    "Требования:\n"
    "- Markdown: заголовки (##), списки, выделение ключевых терминов жирным;\n"
    "- сохраняй все формулы в LaTeX ($...$);\n"
    "- сокращай воду, но не теряй факты, формулы и определения;\n"
    "- структура: «## Ключевые понятия», «## Основное», «## Формулы и "
    "правила», «## Итоги»;\n"
    "- не добавляй информацию, которой нет в источнике."
)


class NoteService:
    def __init__(self, session: AsyncSession, user: User) -> None:
        self.session = session
        self.user = user
        self.repo = NoteRepository(session)

    async def list_notes(
        self, *, search: str | None, subject: str | None
    ) -> list[Note]:
        return list(
            await self.repo.list_for_user(
                self.user.id, search=search, subject=subject
            )
        )

    async def get_note(self, note_id: int) -> Note:
        note = await self.repo.get_owned(note_id, self.user.id)
        if note is None:
            raise NotFoundError("Конспект не найден.")
        return note

    async def create_note(
        self, *, title: str, content: str, subject: str | None
    ) -> Note:
        title = title.strip()
        if not title:
            raise ValidationAppError("Укажите заголовок конспекта.")
        note = await self.repo.create(
            self.user.id, title=title, content=content, subject=subject
        )
        await bump_usage(self.session, self.user.id, notes_created=1)
        return note

    async def update_note(
        self,
        note_id: int,
        *,
        title: str | None = None,
        content: str | None = None,
        subject: str | None = None,
        append: bool = False,
    ) -> Note:
        note = await self.get_note(note_id)
        if title is not None:
            title = title.strip()
            if not title:
                raise ValidationAppError("Заголовок не может быть пустым.")
            note.title = title[:200]
        if content is not None:
            if append and note.content:
                note.content = note.content.rstrip() + "\n\n" + content
            else:
                note.content = content
        if subject is not None:
            note.subject = subject.strip().lower() or None
        await self.session.flush()
        return note

    async def delete_note(self, note_id: int) -> None:
        note = await self.get_note(note_id)
        await self.session.delete(note)
        await self.session.flush()

    # ---------------- ИИ-суммаризация ----------------
    async def summarize(self, text: str) -> dict[str, Any]:
        """Создаёт краткий конспект из большого текста (текстовая модель)."""
        text = text.strip()
        if len(text) < 200:
            raise ValidationAppError(
                "Текст слишком короткий для конспектирования "
                "(минимум 200 символов)."
            )
        if len(text) > 100_000:
            raise ValidationAppError("Текст слишком длинный (максимум 100 000 символов).")

        config = await get_ai_config(self.session, "chat")
        if not config.configured:
            from app.core.exceptions import AINotConfiguredError

            raise AINotConfiguredError()

        await check_and_count_ai_request(self.session, self.user.id)

        messages = [
            AIMessage(role="system", content=SUMMARIZE_PROMPT),
            AIMessage(role="user", content=text[:100_000]),
        ]
        provider = create_provider(config)
        try:
            result = await provider.chat(
                messages,
                model=config.model or "",
                temperature=0.3,
                max_tokens=min(config.max_tokens, 4096),
            )
        finally:
            await provider.aclose()

        content = result.content.strip()
        if not content:
            from app.core.exceptions import ExternalServiceError

            raise ExternalServiceError(
                "ИИ не смог составить конспект — попробуйте ещё раз."
            )
        # Заголовок — первая строка-заголовок или первые 60 символов
        title = "Краткий конспект"
        for line in content.splitlines():
            stripped = line.strip().lstrip("#").strip()
            if stripped:
                title = stripped[:80]
                break
        return {"title": title, "content": content}
