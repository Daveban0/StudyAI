"""Pydantic-схемы чата ИИ-репетитора."""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.database.models import CHAT_MODES


class SessionIn(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    subject: str | None = Field(default=None, max_length=100)
    mode: str | None = None

    @field_validator("mode")
    @classmethod
    def _mode(cls, v: str | None) -> str | None:
        if v is None:
            return None
        if v not in CHAT_MODES:
            raise ValueError("Неизвестный режим чата.")
        return v

    @field_validator("subject")
    @classmethod
    def _subject(cls, v: str | None) -> str | None:
        return v.strip().lower() if v else None


class SessionUpdateIn(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    subject: str | None = Field(default=None, max_length=100)
    mode: str | None = None

    @field_validator("mode")
    @classmethod
    def _mode(cls, v: str | None) -> str | None:
        if v is None:
            return None
        if v not in CHAT_MODES:
            raise ValueError("Неизвестный режим чата.")
        return v

    @field_validator("subject")
    @classmethod
    def _subject(cls, v: str | None) -> str | None:
        return v.strip().lower() if v else None


class SessionOut(BaseModel):
    id: int
    title: str
    subject: str | None
    mode: str | None
    message_count: int = 0
    created_at: datetime
    updated_at: datetime


class MessageOut(BaseModel):
    id: int
    role: str
    content: str
    model_name: str | None
    total_tokens: int | None
    created_at: datetime

    model_config = {"from_attributes": True}


class MessagesOut(BaseModel):
    items: list[MessageOut]


class SendMessageIn(BaseModel):
    content: str = Field(min_length=1, max_length=8000)
    mode: str = "explain"
    subject: str | None = Field(default=None, max_length=100)

    @field_validator("mode")
    @classmethod
    def _mode(cls, v: str) -> str:
        if v not in CHAT_MODES:
            raise ValueError("Неизвестный режим чата.")
        return v

    @field_validator("subject")
    @classmethod
    def _subject(cls, v: str | None) -> str | None:
        return v.strip().lower() if v else None
