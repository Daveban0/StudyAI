"""Агрегатор роутеров API v1."""
from __future__ import annotations

from fastapi import APIRouter

from app.api.v1.routers import health

api_router = APIRouter()
api_router.include_router(health.router, tags=["health"])

# Этап 3: auth, users
# Этап 5: chats (ИИ-репетитор)
# Этап 6: uploads (фото/PDF)
# Этап 7: notes
# Этап 8: tests
# Этап 9: schedule, reminders, notifications
# Этап 10: statistics, goals
# Этап 11: admin
