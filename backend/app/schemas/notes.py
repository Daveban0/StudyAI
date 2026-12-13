"""Pydantic-схемы конспектов."""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field, field_validator


class NoteIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    content: str = Field(default="", max_length=500_000)
    subject: str | None = Field(default=None, max_length=100)

    @field_validator("subject")
    @classmethod
    def _subject(cls, v: str | None) -> str | None:
        return v.strip().lower() if v else None


class NoteUpdateIn(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    content: str | None = Field(default=None, max_length=500_000)
    subject: str | None = Field(default=None, max_length=100)
    # True → добавить content в конец (сохранение ответа из чата)
    append: bool = False

    @field_validator("subject")
    @classmethod
    def _subject(cls, v: str | None) -> str | None:
        return v.strip().lower() if v else None


class NoteOut(BaseModel):
    id: int
    title: str
    content: str
    subject: str | None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class NoteListItem(BaseModel):
    id: int
    title: str
    subject: str | None
    excerpt: str
    updated_at: datetime


class SummarizeIn(BaseModel):
    text: str = Field(min_length=1, max_length=100_000)


class SummarizeOut(BaseModel):
    title: str
    content: str
