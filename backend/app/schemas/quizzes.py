"""Pydantic-схемы тестов: строгая валидация JSON генерации ИИ."""
from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal, Union

from pydantic import BaseModel, Field, field_validator


# ---------------- Вопросы (дискриминатор по type) ----------------
class ChoiceQuestion(BaseModel):
    type: Literal["choice"]
    id: str = Field(min_length=1, max_length=64)
    question: str = Field(min_length=1, max_length=2000)
    options: list[str] = Field(min_length=2, max_length=6)
    correct: int = Field(ge=0, le=5)
    explanation: str = Field(min_length=1, max_length=4000)

    @field_validator("correct")
    @classmethod
    def _correct_in_range(cls, v: int, info) -> int:  # type: ignore[no-untyped-def]
        options = info.data.get("options")
        if options is not None and v >= len(options):
            raise ValueError("correct вне диапазона options")
        return v


class TextQuestion(BaseModel):
    type: Literal["text"]
    id: str = Field(min_length=1, max_length=64)
    question: str = Field(min_length=1, max_length=2000)
    correct: str = Field(min_length=1, max_length=500)
    explanation: str = Field(min_length=1, max_length=4000)


Question = Annotated[
    Union[ChoiceQuestion, TextQuestion], Field(discriminator="type")
]


class QuizPayload(BaseModel):
    """JSON, который генерирует ИИ и валидирует сервер."""

    version: Literal[1] = 1
    questions: list[Question] = Field(min_length=1, max_length=30)


# ---------------- Вход/выход API ----------------
DIFFICULTIES = ("easy", "medium", "hard")

DIFFICULTY_LABELS = {
    "easy": "лёгкий",
    "medium": "средний",
    "hard": "сложный",
}


class QuizGenerateIn(BaseModel):
    subject: str = Field(min_length=1, max_length=100)
    topic: str = Field(min_length=2, max_length=200)
    difficulty: Literal["easy", "medium", "hard"] = "medium"
    question_count: int = Field(default=5, ge=3, le=20)
    template: str | None = Field(default=None, max_length=64)

    @field_validator("subject", "topic")
    @classmethod
    def _strip(cls, v: str) -> str:
        return v.strip()


class QuizOut(BaseModel):
    id: int
    title: str
    subject: str | None
    topic: str
    difficulty: str
    question_count: int
    created_at: datetime

    model_config = {"from_attributes": True}


class QuizDetail(BaseModel):
    id: int
    title: str
    subject: str | None
    topic: str
    difficulty: str
    question_count: int
    created_at: datetime
    # Без ответов и объяснений — защита от подглядывания
    questions: list[dict]


class QuizTemplate(BaseModel):
    id: str
    name: str
    subject: str


class AttemptIn(BaseModel):
    """Ответы: {id_вопроса: ответ}. Для choice — индекс (int), для text — строка."""

    answers: dict[str, str | int] = Field(default_factory=dict)


class QuestionReview(BaseModel):
    id: str
    question: str
    type: str
    your_answer: str | int | None
    correct_answer: str | int
    correct: bool
    explanation: str
    options: list[str] | None = None


class AttemptOut(BaseModel):
    id: int
    quiz_id: int
    score: int
    total: int
    created_at: datetime
    review: list[QuestionReview]


class AttemptListItem(BaseModel):
    id: int
    score: int
    total: int
    created_at: datetime
