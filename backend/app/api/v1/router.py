"""Агрегатор роутеров API v1."""
from __future__ import annotations

from fastapi import APIRouter

from app.api.v1.routers import (
    admin,
    auth,
    chats,
    health,
    notes,
    quizzes,
    schedule,
    stats,
    uploads,
    users,
)

api_router = APIRouter()
api_router.include_router(health.router, tags=["health"])
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(chats.router)
api_router.include_router(uploads.router)
api_router.include_router(notes.router)
api_router.include_router(quizzes.router)
api_router.include_router(schedule.router)
api_router.include_router(schedule.notifications_router)
api_router.include_router(stats.stats_router)
api_router.include_router(stats.goals_router)
api_router.include_router(stats.study_router)
api_router.include_router(admin.router)
# Этап 7: notes
# Этап 8: tests
# Этап 9: schedule, reminders, notifications
# Этап 10: statistics, goals
# Этап 11: admin
