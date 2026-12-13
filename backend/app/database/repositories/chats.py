"""Репозитории чатов: сессии и сообщения."""
from __future__ import annotations

from typing import Sequence

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import ChatMessage, ChatSession
from app.database.repositories.base import BaseRepository


class ChatSessionRepository(BaseRepository[ChatSession]):
    model = ChatSession

    async def list_for_user(
        self, user_id: int, *, subject: str | None = None, limit: int = 200
    ) -> list[tuple[ChatSession, int]]:
        """Сессии пользователя с числом сообщений (для списка диалогов)."""
        stmt = (
            select(ChatSession, func.count(ChatMessage.id).label("msg_count"))
            .outerjoin(ChatMessage, ChatMessage.session_id == ChatSession.id)
            .where(ChatSession.user_id == user_id)
            .group_by(ChatSession.id)
            .order_by(ChatSession.updated_at.desc())
            .limit(limit)
        )
        if subject:
            stmt = stmt.where(ChatSession.subject == subject)
        result = await self.session.execute(stmt)
        return [(row[0], int(row[1])) for row in result.all()]

    async def get_owned(self, session_id: int, user_id: int) -> ChatSession | None:
        """Сессия только своего владельца (защита от IDOR)."""
        stmt = select(ChatSession).where(
            ChatSession.id == session_id,
            ChatSession.user_id == user_id,
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def create(
        self,
        user_id: int,
        *,
        title: str = "Новый диалог",
        subject: str | None = None,
        mode: str | None = None,
    ) -> ChatSession:
        entity = ChatSession(
            user_id=user_id, title=title[:200], subject=subject, mode=mode
        )
        return await self.add(entity)

    async def touch(
        self,
        session: ChatSession,
        *,
        title: str | None = None,
        subject: str | None = None,
        mode: str | None = None,
    ) -> None:
        if title is not None:
            session.title = title[:200]
        if subject is not None:
            session.subject = subject
        if mode is not None:
            session.mode = mode
        await self.session.flush()


class ChatMessageRepository(BaseRepository[ChatMessage]):
    model = ChatMessage

    async def list_for_session(
        self, session_id: int, *, limit: int = 200
    ) -> Sequence[ChatMessage]:
        stmt = (
            select(ChatMessage)
            .where(ChatMessage.session_id == session_id)
            .order_by(ChatMessage.id)
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        return result.scalars().all()

    async def recent_for_context(
        self, session_id: int, *, limit: int = 20
    ) -> list[ChatMessage]:
        """Последние N сообщений для контекстного окна (экономия токенов)."""
        stmt = (
            select(ChatMessage)
            .where(ChatMessage.session_id == session_id)
            .order_by(ChatMessage.id.desc())
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        return list(reversed(list(result.scalars().all())))

    async def add_message(
        self,
        session_id: int,
        user_id: int,
        *,
        role: str,
        content: str,
        model_name: str | None = None,
        prompt_tokens: int | None = None,
        completion_tokens: int | None = None,
        total_tokens: int | None = None,
        meta: dict | None = None,
    ) -> ChatMessage:
        entity = ChatMessage(
            session_id=session_id,
            user_id=user_id,
            role=role,
            content=content,
            model_name=model_name,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            meta=meta,
        )
        return await self.add(entity)

    async def clear_for_session(self, session_id: int) -> int:
        from sqlalchemy import delete

        result = await self.session.execute(
            delete(ChatMessage).where(ChatMessage.session_id == session_id)
        )
        return int(result.rowcount or 0)
