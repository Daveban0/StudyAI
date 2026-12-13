"""Эндпоинты статистики, целей и учёта времени обучения."""
from __future__ import annotations

import logging
from datetime import date

from fastapi import APIRouter, Query, status
from pydantic import BaseModel

from app.api.dependencies import CurrentUser, DbDep
from app.schemas.goals import GoalIn, GoalOut, GoalUpdateIn, ProgressIn
from app.schemas.stats import StatsSummary
from app.services.goals import GoalService, to_out as goal_to_out
from app.services.stats import StatsService
from app.services.study import StudySessionService

logger = logging.getLogger(__name__)
stats_router = APIRouter(prefix="/stats", tags=["stats"])
goals_router = APIRouter(prefix="/goals", tags=["goals"])
study_router = APIRouter(prefix="/study-sessions", tags=["study"])


# ---------------- Статистика ----------------
@stats_router.get(
    "/summary", response_model=StatsSummary, summary="Сводка статистики"
)
async def stats_summary(
    user: CurrentUser,
    db: DbDep,
    days: int = Query(default=14, ge=7, le=90),
) -> StatsSummary:
    service = StatsService(db, user)
    return await service.summary(days=days)


# ---------------- Цели ----------------
@goals_router.get("", response_model=list[GoalOut], summary="Мои цели")
async def list_goals(
    user: CurrentUser,
    db: DbDep,
    status_filter: str | None = Query(default=None, alias="status"),
) -> list[GoalOut]:
    service = GoalService(db, user)
    goals = await service.list_goals(status=status_filter)
    today = date.today()
    return [goal_to_out(g, today) for g in goals]


@goals_router.post(
    "",
    response_model=GoalOut,
    status_code=status.HTTP_201_CREATED,
    summary="Создать цель",
)
async def create_goal(
    payload: GoalIn, user: CurrentUser, db: DbDep
) -> GoalOut:
    service = GoalService(db, user)
    goal = await service.create_goal(
        title=payload.title,
        description=payload.description,
        target_value=payload.target_value,
        unit=payload.unit,
        deadline=payload.deadline,
    )
    return goal_to_out(goal)


@goals_router.patch("/{goal_id}", response_model=GoalOut, summary="Изменить цель")
async def update_goal(
    goal_id: int, payload: GoalUpdateIn, user: CurrentUser, db: DbDep
) -> GoalOut:
    service = GoalService(db, user)
    goal = await service.update_goal(
        goal_id,
        title=payload.title,
        description=payload.description,
        target_value=payload.target_value,
        unit=payload.unit,
        deadline=payload.deadline,
        status=payload.status,
    )
    return goal_to_out(goal)


@goals_router.post(
    "/{goal_id}/progress",
    response_model=GoalOut,
    summary="Добавить прогресс (+N к текущему значению)",
)
async def add_progress(
    goal_id: int, payload: ProgressIn, user: CurrentUser, db: DbDep
) -> GoalOut:
    service = GoalService(db, user)
    goal = await service.add_progress(goal_id, payload.delta)
    return goal_to_out(goal)


@goals_router.delete("/{goal_id}", summary="Удалить цель")
async def delete_goal(
    goal_id: int, user: CurrentUser, db: DbDep
) -> dict[str, str]:
    service = GoalService(db, user)
    await service.delete_goal(goal_id)
    return {"message": "Цель удалена."}


# ---------------- Учёт времени обучения ----------------
class StudyOut(BaseModel):
    session_id: int
    started_at: date | str | None = None
    duration_seconds: int
    today_seconds: int
    state: str


@study_router.post(
    "/start", response_model=StudyOut, summary="Начать учёт времени"
)
async def study_start(user: CurrentUser, db: DbDep) -> StudyOut:
    service = StudySessionService(db, user)
    s = await service.start()
    return StudyOut(
        session_id=s.id,
        started_at=s.started_at.isoformat() if s.started_at else None,
        duration_seconds=s.duration_seconds,
        today_seconds=await service.today_seconds(),
        state="active",
    )


@study_router.post("/ping", response_model=StudyOut, summary="Продлить учёт")
async def study_ping(user: CurrentUser, db: DbDep) -> StudyOut:
    service = StudySessionService(db, user)
    s = await service.ping()
    return StudyOut(
        session_id=s.id if s else 0,
        started_at=s.started_at.isoformat() if s and s.started_at else None,
        duration_seconds=s.duration_seconds if s else 0,
        today_seconds=await service.today_seconds(),
        state="active" if s else "idle",
    )


@study_router.post("/stop", response_model=StudyOut, summary="Остановить учёт")
async def study_stop(user: CurrentUser, db: DbDep) -> StudyOut:
    service = StudySessionService(db, user)
    s = await service.stop()
    return StudyOut(
        session_id=s.id if s else 0,
        started_at=s.started_at.isoformat() if s and s.started_at else None,
        duration_seconds=s.duration_seconds if s else 0,
        today_seconds=await service.today_seconds(),
        state="stopped",
    )


@study_router.get(
    "/today", summary="Секунд обучения сегодня"
)
async def study_today(user: CurrentUser, db: DbDep) -> dict[str, int]:
    service = StudySessionService(db, user)
    return {"seconds": await service.today_seconds()}
