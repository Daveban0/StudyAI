"""Репозиторий конспектов с поиском и фильтрацией."""
from __future__ import annotations

from typing import Sequence

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import Note
from app.database.repositories.base import BaseRepository


class NoteRepository(BaseRepository[Note]):
    model = Note

    async def list_for_user(
        self,
        user_id: int,
        *,
        search: str | None = None,
        subject: str | None = None,
        limit: int = 200,
        offset: int = 0,
    ) -> Sequence[Note]:
        """Список конспектов: поиск по заголовку и содержимому (ILIKE)."""
        stmt = select(Note).where(Note.user_id == user_id)
        if search:
            pattern = f"%{search.strip()}%"
            stmt = stmt.where(
                Note.title.ilike(pattern) | Note.content.ilike(pattern)
            )
        if subject:
            stmt = stmt.where(Note.subject == subject.strip().lower())
        stmt = (
            stmt.order_by(Note.updated_at.desc())
            .offset(max(offset, 0))
            .limit(min(max(limit, 1), 500))
        )
        result = await self.session.execute(stmt)
        return result.scalars().all()

    async def get_owned(self, note_id: int, user_id: int) -> Note | None:
        """Конспект только своего владельца (защита от IDOR)."""
        stmt = select(Note).where(Note.id == note_id, Note.user_id == user_id)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def create(
        self,
        user_id: int,
        *,
        title: str,
        content: str = "",
        subject: str | None = None,
    ) -> Note:
        note = Note(
            user_id=user_id,
            title=title.strip()[:200],
            content=content,
            subject=subject.strip().lower() if subject else None,
        )
        return await self.add(note)

    async def search_count(
        self, user_id: int, search: str | None = None
    ) -> int:
        stmt = select(func.count()).select_from(Note).where(
            Note.user_id == user_id
        )
        if search:
            pattern = f"%{search.strip()}%"
            stmt = stmt.where(
                Note.title.ilike(pattern) | Note.content.ilike(pattern)
            )
        result = await self.session.execute(stmt)
        return int(result.scalar_one())
