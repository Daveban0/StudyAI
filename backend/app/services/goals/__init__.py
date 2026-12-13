"""Сервис целей: CRUD, прогресс, автозавершение."""
from __future__ import annotations

import logging
from datetime import date, datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError, ValidationAppError
from app.database.models import LearningGoal, User
from app.schemas.goals import GoalOut

logger = logging.getLogger(__name__)


def to_out(goal: LearningGoal, today: date | None = None) -> GoalOut:
    today = today or datetime.now(timezone.utc).date()
    percent = (
        round(min(goal.current_value / goal.target_value * 100.0, 100.0), 1)
        if goal.target_value
        else 0.0
    )
    overdue = bool(
        goal.deadline
        and goal.deadline < today
        and goal.status == "active"
    )
    return GoalOut(
        id=goal.id,
        title=goal.title,
        description=goal.description,
        target_value=goal.target_value,
        current_value=goal.current_value,
        unit=goal.unit,
        deadline=goal.deadline,
        status=goal.status,
        progress_percent=percent,
        is_overdue=overdue,
        created_at=goal.created_at,
        updated_at=goal.updated_at,
    )


class GoalService:
    def __init__(self, session: AsyncSession, user: User) -> None:
        self.session = session
        self.user = user

    async def list_goals(self, status: str | None = None) -> list[LearningGoal]:
        stmt = select(LearningGoal).where(
            LearningGoal.user_id == self.user.id
        )
        if status:
            stmt = stmt.where(LearningGoal.status == status)
        stmt = stmt.order_by(
            LearningGoal.status.asc(), LearningGoal.deadline.asc().nulls_last()
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_goal(self, goal_id: int) -> LearningGoal:
        result = await self.session.execute(
            select(LearningGoal).where(
                LearningGoal.id == goal_id,
                LearningGoal.user_id == self.user.id,
            )
        )
        goal = result.scalar_one_or_none()
        if goal is None:
            raise NotFoundError("Цель не найдена.")
        return goal

    async def create_goal(
        self,
        *,
        title: str,
        description: str | None,
        target_value: float,
        unit: str,
        deadline: date | None,
    ) -> LearningGoal:
        goal = LearningGoal(
            user_id=self.user.id,
            title=title.strip(),
            description=description,
            target_value=target_value,
            current_value=0.0,
            unit=unit.strip() or "заданий",
            deadline=deadline,
            status="active",
        )
        self.session.add(goal)
        await self.session.flush()
        return goal

    async def update_goal(self, goal_id: int, **fields) -> LearningGoal:  # type: ignore[no-untyped-def]
        goal = await self.get_goal(goal_id)
        for key, value in fields.items():
            if value is not None:
                setattr(goal, key, value)
        # Достижение цели → done
        if (
            goal.status == "active"
            and goal.current_value >= goal.target_value
        ):
            goal.status = "done"
        await self.session.flush()
        return goal

    async def add_progress(self, goal_id: int, delta: float) -> LearningGoal:
        goal = await self.get_goal(goal_id)
        if goal.status != "active":
            raise ValidationAppError("Эта цель уже завершена или отменена.")
        goal.current_value = max(0.0, goal.current_value + delta)
        if goal.current_value >= goal.target_value:
            goal.current_value = max(goal.current_value, goal.target_value)
            goal.status = "done"
        await self.session.flush()
        return goal

    async def delete_goal(self, goal_id: int) -> None:
        goal = await self.get_goal(goal_id)
        await self.session.delete(goal)
        await self.session.flush()
