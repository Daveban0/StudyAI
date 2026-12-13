"""Честный учёт времени обучения: сессии с ping (модель study_sessions)."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import StudySession, User

logger = logging.getLogger(__name__)

MAX_SESSION_SECONDS = 12 * 3600  # защита от «зависших» сессий
IDLE_TIMEOUT = timedelta(minutes=15)


class StudySessionService:
    def __init__(self, session: AsyncSession, user: User) -> None:
        self.session = session
        self.user = user

    async def _close_dangling(self, now: datetime) -> None:
        """Завершает открытые сессии, по которым давно не было ping."""
        result = await self.session.execute(
            select(StudySession).where(
                StudySession.user_id == self.user.id,
                StudySession.ended_at.is_(None),
            )
        )
        for s in result.scalars().all():
            last = s.last_ping_at or s.started_at
            if last.tzinfo is None:
                last = last.replace(tzinfo=timezone.utc)
            if now - last > IDLE_TIMEOUT:
                elapsed = min(int((now - last).total_seconds()), MAX_SESSION_SECONDS)
                s.duration_seconds = max(s.duration_seconds, elapsed)
                s.ended_at = now

    async def start(self) -> StudySession:
        now = datetime.now(timezone.utc)
        await self._close_dangling(now)
        # Один открытый активный учёт — закрываем предыдущий
        result = await self.session.execute(
            select(StudySession).where(
                StudySession.user_id == self.user.id,
                StudySession.ended_at.is_(None),
            )
        )
        existing = result.scalars().first()
        if existing:
            return existing
        s = StudySession(user_id=self.user.id, started_at=now, last_ping_at=now)
        self.session.add(s)
        await self.session.flush()
        return s

    async def ping(self) -> StudySession | None:
        now = datetime.now(timezone.utc)
        result = await self.session.execute(
            select(StudySession).where(
                StudySession.user_id == self.user.id,
                StudySession.ended_at.is_(None),
            )
        )
        s = result.scalars().first()
        if s is None:
            return await self.start()
        s.last_ping_at = now
        started = s.started_at
        if started.tzinfo is None:
            started = started.replace(tzinfo=timezone.utc)
        s.duration_seconds = min(
            int((now - started).total_seconds()), MAX_SESSION_SECONDS
        )
        await self.session.flush()
        return s

    async def stop(self) -> StudySession | None:
        now = datetime.now(timezone.utc)
        result = await self.session.execute(
            select(StudySession).where(
                StudySession.user_id == self.user.id,
                StudySession.ended_at.is_(None),
            )
        )
        s = result.scalars().first()
        if s is None:
            return None
        started = s.started_at
        if started.tzinfo is None:
            started = started.replace(tzinfo=timezone.utc)
        last = s.last_ping_at or started
        if last.tzinfo is None:
            last = last.replace(tzinfo=timezone.utc)
        s.duration_seconds = min(
            max(int((now - started).total_seconds()), 0), MAX_SESSION_SECONDS
        )
        s.ended_at = now
        await self.session.flush()

        # Отражаем в дневной статистике
        await self._add_study_seconds(s.duration_seconds, now.date())
        return s

    async def _add_study_seconds(self, seconds: int, day) -> None:  # type: ignore[no-untyped-def]
        from app.database.models import UsageStatistic

        if seconds <= 0:
            return
        result = await self.session.execute(
            select(UsageStatistic).where(
                UsageStatistic.user_id == self.user.id,
                UsageStatistic.date == day,
            )
        )
        row = result.scalar_one_or_none()
        if row is None:
            row = UsageStatistic(user_id=self.user.id, date=day)
            self.session.add(row)
            await self.session.flush()
        row.study_seconds = (row.study_seconds or 0) + seconds
        await self.session.flush()

    async def today_seconds(self) -> int:
        today = datetime.now(timezone.utc).date()
        result = await self.session.execute(
            select(StudySession).where(
                StudySession.user_id == self.user.id,
                StudySession.ended_at.isnot(None),
            )
        )
        total = 0
        for s in result.scalars().all():
            started = s.started_at
            if started.tzinfo is None:
                started = started.replace(tzinfo=timezone.utc)
            if started.date() == today:
                total += s.duration_seconds or 0
        # + открытая сессия
        open_result = await self.session.execute(
            select(StudySession).where(
                StudySession.user_id == self.user.id,
                StudySession.ended_at.is_(None),
            )
        )
        for s in open_result.scalars().all():
            started = s.started_at
            if started.tzinfo is None:
                started = started.replace(tzinfo=timezone.utc)
            if started.date() == today:
                now = datetime.now(timezone.utc)
                total += min(
                    int((now - started).total_seconds()), MAX_SESSION_SECONDS
                )
        return total
