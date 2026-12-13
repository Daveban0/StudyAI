"""Сервис статистики: агрегаты, стрик, графики, сравнение периодов."""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import (
    ChatMessage,
    Note,
    StudySession,
    Test,
    TestResult,
    UsageStatistic,
    User,
)
from app.schemas.stats import (
    ActivityPoint,
    PeriodDelta,
    StatsSummary,
    SubjectBreakdown,
)

logger = logging.getLogger(__name__)


def _day(d: date) -> datetime:
    return datetime(d.year, d.month, d.day, tzinfo=timezone.utc)


class StatsService:
    def __init__(self, session: AsyncSession, user: User) -> None:
        self.session = session
        self.user = user

    async def summary(self, days: int = 14) -> StatsSummary:
        now = datetime.now(timezone.utc)
        today = now.date()
        start14 = today - timedelta(days=days - 1)

        # --- Агрегаты за всё время ---
        usage = await self.session.execute(
            select(
                func.coalesce(func.sum(UsageStatistic.ai_requests), 0),
                func.coalesce(func.sum(UsageStatistic.tests_passed), 0),
                func.coalesce(func.sum(UsageStatistic.study_seconds), 0),
                func.coalesce(func.sum(UsageStatistic.notes_created), 0),
                func.coalesce(func.sum(UsageStatistic.tasks_solved), 0),
            ).where(UsageStatistic.user_id == self.user.id)
        )
        ai_total, tests_total, study_seconds, _notes_usage, tasks_total = (
            usage.one()
        )
        notes_total = int(
            (
                await self.session.execute(
                    select(func.count())
                    .select_from(Note)
                    .where(Note.user_id == self.user.id)
                )
            ).scalar_one()
        )

        avg_percent = await self.session.execute(
            select(func.avg(TestResult.percent)).where(
                TestResult.user_id == self.user.id
            )
        )
        avg_test_percent = float(avg_percent.scalar_one() or 0.0)

        chat_total = await self.session.execute(
            select(func.count(ChatMessage.id))
            .join(ChatMessage.session)
            .where(ChatMessage.role == "assistant")
        )
        # join без явного on — используем relationship-условие
        chat_count = int(chat_total.scalar_one())

        # --- Активность за 14 дней (из usage_statistics, с заполнением нулей) ---
        rows = await self.session.execute(
            select(UsageStatistic).where(
                UsageStatistic.user_id == self.user.id,
                UsageStatistic.date >= start14,
            )
        )
        by_date = {r.date: r for r in rows.scalars().all()}
        activity: list[ActivityPoint] = []
        for offset in range(days):
            d = start14 + timedelta(days=offset)
            row = by_date.get(d)
            activity.append(
                ActivityPoint(
                    date=d,
                    ai_requests=row.ai_requests if row else 0,
                    tests_passed=row.tests_passed if row else 0,
                    study_minutes=(row.study_seconds // 60) if row else 0,
                    notes_created=row.notes_created if row else 0,
                    tasks_solved=row.tasks_solved if row else 0,
                )
            )

        # --- Стрик: подряд дни с любой активностью ---
        streak = await self._streak(today)

        # --- Разбивка по предметам (тесты + конспекты + чаты) ---
        subjects = await self._subjects()

        # --- Сравнение: последние 7 дней vs предыдущие 7 ---
        comparison = await self._comparison(today)

        return StatsSummary(
            streak_days=streak,
            total_ai_requests=int(ai_total),
            total_tests=int(tests_total),
            avg_test_percent=round(avg_test_percent, 1),
            total_study_minutes=int(study_seconds) // 60,
            total_notes=int(notes_total),
            total_chat_messages=chat_count,
            total_tasks_solved=int(tasks_total),
            activity=activity,
            subjects=subjects,
            comparison=comparison,
        )

    async def _streak(self, today: date) -> int:
        rows = await self.session.execute(
            select(UsageStatistic.date)
            .where(UsageStatistic.user_id == self.user.id)
            .order_by(UsageStatistic.date.desc())
            .limit(400)
        )
        active_days = set(rows.scalars().all())

        # Дополнительные источники активности (без usage-строки)
        extra = await self.session.execute(
            select(TestResult.created_at).where(
                TestResult.user_id == self.user.id
            )
        )
        for ts in extra.scalars().all():
            active_days.add((ts or datetime.now(timezone.utc)).date())

        if not active_days:
            return 0

        # Стрик считаем от сегодня или от вчера (сегодня ещё может быть активен)
        cursor = today if today in active_days else today - timedelta(days=1)
        if cursor not in active_days:
            return 0
        streak = 0
        while cursor in active_days:
            streak += 1
            cursor -= timedelta(days=1)
        return streak

    async def _subjects(self) -> list[SubjectBreakdown]:
        counts: dict[str, int] = {}

        tests = await self.session.execute(
            select(Test.subject, func.count(Test.id))
            .where(Test.user_id == self.user.id, Test.subject.isnot(None))
            .group_by(Test.subject)
        )
        for subject, count in tests.all():
            counts[subject] = counts.get(subject, 0) + int(count)

        notes = await self.session.execute(
            select(Note.subject, func.count(Note.id))
            .where(Note.user_id == self.user.id, Note.subject.isnot(None))
            .group_by(Note.subject)
        )
        for subject, count in notes.all():
            counts[subject] = counts.get(subject, 0) + int(count)

        return [
            SubjectBreakdown(subject=s, count=c)
            for s, c in sorted(counts.items(), key=lambda x: -x[1])
        ][:8]

    async def _comparison(self, today: date) -> list[PeriodDelta]:
        cur_start = today - timedelta(days=6)
        prev_start = today - timedelta(days=13)
        prev_end = today - timedelta(days=7)

        async def agg(start: date, end: date) -> tuple[float, float, float]:
            row = await self.session.execute(
                select(
                    func.coalesce(func.sum(UsageStatistic.ai_requests), 0),
                    func.coalesce(func.sum(UsageStatistic.tests_passed), 0),
                    func.coalesce(func.sum(UsageStatistic.study_seconds), 0),
                ).where(
                    UsageStatistic.user_id == self.user.id,
                    UsageStatistic.date >= start,
                    UsageStatistic.date <= end,
                )
            )
            ai, tests, seconds = row.one()
            return float(ai), float(tests), float(seconds) / 60.0

        cur = await agg(cur_start, today)
        prev = await agg(prev_start, prev_end)

        result: list[PeriodDelta] = []
        for metric, c, p in zip(
            ("ai_requests", "tests_passed", "study_minutes"), cur, prev
        ):
            percent = ((c - p) / p * 100.0) if p else None
            result.append(
                PeriodDelta(
                    metric=metric,
                    current=round(c, 1),
                    previous=round(p, 1),
                    percent_change=round(percent, 1) if percent is not None else None,
                )
            )
        return result
