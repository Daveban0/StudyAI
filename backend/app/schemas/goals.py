"""Pydantic-схемы целей."""
from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class GoalIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    target_value: float = Field(gt=0, le=1_000_000)
    unit: str = Field(default="заданий", max_length=32)
    deadline: date | None = None


class GoalUpdateIn(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    target_value: float | None = Field(default=None, gt=0, le=1_000_000)
    unit: str | None = Field(default=None, max_length=32)
    deadline: date | None = None
    status: Literal["active", "done", "cancelled"] | None = None


class ProgressIn(BaseModel):
    delta: float = Field(default=1.0, ge=-1_000_000, le=1_000_000)


class GoalOut(BaseModel):
    id: int
    title: str
    description: str | None
    target_value: float
    current_value: float
    unit: str
    deadline: date | None
    status: str
    progress_percent: float
    is_overdue: bool
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
