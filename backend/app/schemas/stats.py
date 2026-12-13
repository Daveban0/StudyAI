"""Pydantic-схемы статистики."""
from __future__ import annotations

from datetime import date

from pydantic import BaseModel


class ActivityPoint(BaseModel):
    date: date
    ai_requests: int = 0
    tests_passed: int = 0
    study_minutes: int = 0
    notes_created: int = 0
    tasks_solved: int = 0


class SubjectBreakdown(BaseModel):
    subject: str
    count: int


class PeriodDelta(BaseModel):
    metric: str
    current: float
    previous: float
    percent_change: float | None  # None, если предыдущий период пуст


class StatsSummary(BaseModel):
    streak_days: int
    total_ai_requests: int
    total_tests: int
    avg_test_percent: float
    total_study_minutes: int
    total_notes: int
    total_chat_messages: int
    total_tasks_solved: int
    activity: list[ActivityPoint]
    subjects: list[SubjectBreakdown]
    comparison: list[PeriodDelta]
