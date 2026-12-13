"""Модели тестов/тренировок: tests, test_questions, test_results."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base
from app.database.models._types import JSONType, ts_column

DIFFICULTIES: tuple[str, ...] = ("easy", "medium", "hard")
TEST_STATUSES: tuple[str, ...] = ("generating", "ready", "completed", "failed")


class Test(Base):
    """Сгенерированный тест пользователя."""

    __tablename__ = "tests"
    __table_args__ = (
        CheckConstraint(
            "difficulty IN ('easy','medium','hard')", name="difficulty_valid"
        ),
        CheckConstraint(
            "status IN ('generating','ready','completed','failed')",
            name="status_valid",
        ),
        Index("ix_tests_user_id_created_at", "user_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    subject: Mapped[str] = mapped_column(String(100), nullable=False)
    topic: Mapped[str] = mapped_column(String(200), nullable=False)
    difficulty: Mapped[str] = mapped_column(
        String(8), nullable=False, default="medium", server_default="medium"
    )
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="generating", server_default="generating"
    )
    created_at: Mapped[datetime] = ts_column()
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    questions: Mapped[list["TestQuestion"]] = relationship(
        back_populates="test",
        cascade="all, delete-orphan",
        passive_deletes=True,
        lazy="selectin",
        order_by="TestQuestion.position",
    )
    results: Mapped[list["TestResult"]] = relationship(
        back_populates="test",
        cascade="all, delete-orphan",
        passive_deletes=True,
        lazy="selectin",
    )


class TestQuestion(Base):
    __tablename__ = "test_questions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    test_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("tests.id", ondelete="CASCADE"),
        nullable=False,
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    question: Mapped[str] = mapped_column(Text, nullable=False)
    # Варианты ответов (список строк); для свободного ответа — пустой список
    options: Mapped[list] = mapped_column(JSONType, nullable=False, default=list)
    correct_answer: Mapped[str] = mapped_column(Text, nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False, default="")
    topic: Mapped[str | None] = mapped_column(String(200), nullable=True)

    test: Mapped[Test] = relationship(back_populates="questions")


class TestResult(Base):
    __tablename__ = "test_results"
    __table_args__ = (Index("ix_test_results_user_id_created_at", "user_id", "created_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    test_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("tests.id", ondelete="CASCADE"),
        nullable=False,
    )
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    correct_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    percent: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    # Ответы: [{"question_id", "user_answer", "is_correct", "topic"}]
    answers: Mapped[list] = mapped_column(JSONType, nullable=False, default=list)
    # Темы, которые стоит повторить
    topics_to_review: Mapped[list] = mapped_column(JSONType, nullable=False, default=list)
    time_spent_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = ts_column()

    test: Mapped[Test] = relationship(back_populates="results")
