"""Сервис тестов: генерация через ИИ (строгая Pydantic-валидация JSON),
сохранение в реляционную схему tests/test_questions/test_results,
попытки, оценка и разбор ошибок."""
from __future__ import annotations

import json
import logging
import re
from typing import Any

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import (
    AINotConfiguredError,
    ExternalServiceError,
    NotFoundError,
    ValidationAppError,
)
from app.database.models import Test, TestQuestion, TestResult, User
from app.schemas.quizzes import (
    AttemptOut,
    QuestionReview,
    QuizDetail,
    QuizGenerateIn,
    QuizPayload,
)
from app.services.ai.base import AIMessage
from app.services.stats.daily import bump_usage
from app.services.ai.factory import create_provider, get_ai_config
from app.services.ai.quota import check_and_count_ai_request

logger = logging.getLogger(__name__)

# ---------------- Встроенные шаблоны генерации ----------------
TEMPLATES: list[dict[str, str]] = [
    {"id": "ru-orthography", "name": "Русский язык: орфограммы", "subject": "русский язык"},
    {"id": "ru-syntax", "name": "Русский язык: синтаксис", "subject": "русский язык"},
    {"id": "math-equations", "name": "Математика: уравнения", "subject": "математика"},
    {"id": "math-percent", "name": "Математика: проценты и пропорции", "subject": "математика"},
    {"id": "physics-mechanics", "name": "Физика: механика", "subject": "физика"},
    {"id": "english-vocab", "name": "Английский язык: лексика", "subject": "английский язык"},
    {"id": "bio-basics", "name": "Биология: основные понятия", "subject": "биология"},
    {"id": "history-dates", "name": "История: даты и события", "subject": "история"},
]

GEN_SYSTEM_PROMPT = (
    "Ты генератор школьных тестов для платформы Study AI.\n"
    "Верни ТОЛЬКО JSON без пояснений и без markdown, строго по схеме:\n"
    '{"version": 1, "questions": [...]}\n'
    "Каждый вопрос — один из двух типов:\n"
    '• {"type": "choice", "id": "q1", "question": "...", "options": ["..."], '
    '"correct": 0, "explanation": "..."} — correct: индекс верного варианта '
    "(с нуля), options: 3–5 вариантов;\n"
    '• {"type": "text", "id": "q2", "question": "...", "correct": "ответ", '
    '"explanation": "..."} — короткий ответ (1–3 слова, точное совпадение).\n'
    "Требования:\n"
    "- ровно столько вопросов, сколько указано; id уникальны (q1, q2, …);\n"
    "- один верный ответ на вопрос, правдоподобные варианты-ловушки;\n"
    "- explanation — краткое объяснение, почему верен именно этот ответ;\n"
    "- тема и сложность соответствуют запросу ученика."
)


def _normalize_text(value: str) -> str:
    """Нормализация текстового ответа: регистр, пробелы, ё→е."""
    v = value.strip().lower().replace("ё", "е")
    v = re.sub(r"\s+", " ", v)
    return v.strip(".!?,;:")


def _safe_int(value: Any) -> int | None:
    try:
        return int(str(value))
    except (TypeError, ValueError):
        return None


class QuizService:
    def __init__(self, session: AsyncSession, user: User) -> None:
        self.session = session
        self.user = user

    # ---------------- генерация ----------------
    async def generate(self, params: QuizGenerateIn) -> Test:
        config = await get_ai_config(self.session, "chat")
        if not config.configured:
            raise AINotConfiguredError()
        await check_and_count_ai_request(self.session, self.user.id)

        template_hint = ""
        if params.template:
            template = next(
                (t for t in TEMPLATES if t["id"] == params.template), None
            )
            if template is None:
                raise ValidationAppError("Неизвестный шаблон генерации.")
            template_hint = (
                f"\nШаблон: {template['name']} (предмет: {template['subject']})."
            )

        difficulty_label = {
            "easy": "лёгкая",
            "medium": "средняя",
            "hard": "сложная",
        }[params.difficulty]
        user_prompt = (
            f"Предмет: {params.subject}.\n"
            f"Тема: {params.topic}.\n"
            f"Сложность: {difficulty_label}.\n"
            f"Количество вопросов: {params.question_count}.{template_hint}"
        )

        messages = [
            AIMessage(role="system", content=GEN_SYSTEM_PROMPT),
            AIMessage(role="user", content=user_prompt),
        ]
        provider = create_provider(config)
        try:
            for attempt in (1, 2):  # одна повторная попытка при битом JSON
                result = await provider.chat(
                    messages,
                    model=config.model or "",
                    temperature=0.6,
                    max_tokens=min(
                        config.max_tokens, 4096 + params.question_count * 300
                    ),
                )
                payload = self._parse_payload(result.content)
                if payload is not None:
                    return await self._persist(params, payload)
                logger.warning(
                    "Генерация теста: попытка %s не прошла валидацию", attempt
                )
                messages.append(
                    AIMessage(
                        role="user",
                        content=(
                            "JSON невалиден или не соответствует схеме. "
                            "Верни исправленный JSON целиком, без комментариев."
                        ),
                    )
                )
        finally:
            await provider.aclose()

        raise ExternalServiceError(
            "ИИ вернул некорректный формат теста. Попробуйте ещё раз."
        )

    @staticmethod
    def _parse_payload(raw: str) -> QuizPayload | None:
        text = raw.strip()
        match = re.search(r"\{.*\}", text, re.DOTALL)  # markdown-обёртка
        if match:
            text = match.group(0)
        try:
            data = json.loads(text)
            return QuizPayload.model_validate(data)
        except (json.JSONDecodeError, ValidationError):
            return None

    async def _persist(
        self, params: QuizGenerateIn, payload: QuizPayload
    ) -> Test:
        title = f"{params.topic.capitalize()} ({params.difficulty})"
        test = Test(
            user_id=self.user.id,
            subject=params.subject.lower(),
            topic=params.topic,
            difficulty=params.difficulty,
            status="ready",
        )
        self.session.add(test)
        # Наполняем relationship ДО flush, пока объект pending:
        # коллекция инициализируется в Python без ленивой загрузки.
        for position, q in enumerate(payload.questions):
            if q.type == "choice":  # type: ignore[union-attr]
                correct_answer = str(q.correct)  # type: ignore[union-attr]
                options = list(q.options)  # type: ignore[union-attr]
            else:
                correct_answer = str(q.correct)  # type: ignore[union-attr]
                options = []
            test.questions.append(
                TestQuestion(
                    test_id=test.id if test.id is not None else 0,
                    position=position,
                    question=q.question,  # type: ignore[union-attr]
                    options=options,
                    correct_answer=correct_answer,
                    explanation=q.explanation,  # type: ignore[union-attr]
                    topic=params.topic,
                )
            )
        await self.session.flush()
        return test

    # ---------------- список/чтение ----------------
    async def list_quizzes(self) -> list[Test]:
        result = await self.session.execute(
            select(Test)
            .where(Test.user_id == self.user.id)
            .order_by(Test.created_at.desc())
        )
        return list(result.scalars().all())

    async def get_quiz(self, quiz_id: int) -> Test:
        stmt = select(Test).where(
            Test.id == quiz_id, Test.user_id == self.user.id
        )
        result = await self.session.execute(stmt)
        test = result.scalar_one_or_none()
        if test is None:
            raise NotFoundError("Тест не найден.")
        return test

    @staticmethod
    def _title(quiz: Test) -> str:
        return f"{quiz.topic.capitalize()} ({quiz.difficulty})"

    def to_out(self, quiz: Test) -> "QuizOut":
        from app.schemas.quizzes import QuizOut

        return QuizOut(
            id=quiz.id,
            title=self._title(quiz),
            subject=quiz.subject,
            topic=quiz.topic,
            difficulty=quiz.difficulty,
            question_count=len(quiz.questions),
            created_at=quiz.created_at,
        )

    def detail(self, quiz: Test) -> QuizDetail:
        """Вопросы БЕЗ ответов (защита от подглядывания)."""
        questions = []
        for q in sorted(quiz.questions, key=lambda x: x.position):
            questions.append(
                {
                    "id": f"q{q.position + 1}",
                    "type": "choice" if q.options else "text",
                    "question": q.question,
                    "options": q.options or None,
                }
            )
        return QuizDetail(
            id=quiz.id,
            title=self._title(quiz),
            subject=quiz.subject,
            topic=quiz.topic,
            difficulty=quiz.difficulty,
            question_count=len(questions),
            created_at=quiz.created_at,
            questions=questions,
        )

    async def delete_quiz(self, quiz_id: int) -> None:
        quiz = await self.get_quiz(quiz_id)
        # cascade="all, delete-orphan" удалит вопросы и результаты
        await self.session.delete(quiz)
        await self.session.flush()

    # ---------------- попытки и разбор ----------------
    async def submit_attempt(
        self, quiz_id: int, answers: dict[str, Any]
    ) -> AttemptOut:
        quiz = await self.get_quiz(quiz_id)
        questions = sorted(quiz.questions, key=lambda x: x.position)

        review: list[QuestionReview] = []
        answer_rows: list[dict[str, Any]] = []
        correct_count = 0
        topics_to_review: list[str] = []

        for q in questions:
            qid = f"q{q.position + 1}"
            given = answers.get(qid)
            is_choice = bool(q.options)

            if is_choice:
                correct_value: str | int = int(q.correct_answer)
                ok = given is not None and _safe_int(given) == correct_value
                your: str | int | None = (
                    _safe_int(given) if given is not None else None
                )
                if your is None and isinstance(given, str):
                    your = given
            else:
                correct_value = q.correct_answer
                ok = (
                    isinstance(given, str)
                    and _normalize_text(given)
                    == _normalize_text(q.correct_answer)
                )
                your = given if isinstance(given, str) else None

            if ok:
                correct_count += 1
            elif q.topic:
                topics_to_review.append(q.topic)

            answer_rows.append(
                {
                    "question_id": q.id,
                    "user_answer": given if isinstance(given, (str, int)) else None,
                    "is_correct": ok,
                    "topic": q.topic,
                }
            )
            review.append(
                QuestionReview(
                    id=qid,
                    question=q.question,
                    type="choice" if is_choice else "text",
                    your_answer=your,
                    correct_answer=correct_value,
                    correct=ok,
                    explanation=q.explanation,
                    options=q.options or None,
                )
            )

        total = len(questions)
        percent = (correct_count * 100.0 / total) if total else 0.0
        from datetime import datetime, timezone

        result = TestResult(
            test_id=quiz.id,
            user_id=self.user.id,
            correct_count=correct_count,
            total_count=total,
            percent=round(percent, 1),
            answers=answer_rows,
            topics_to_review=sorted(set(topics_to_review)),
            time_spent_seconds=0,
        )
        self.session.add(result)
        if quiz.status != "completed":
            quiz.status = "completed"
            quiz.completed_at = datetime.now(timezone.utc)
        await self.session.flush()
        await bump_usage(
            self.session,
            self.user.id,
            tests_passed=1,
            tasks_solved=correct_count,
        )

        return AttemptOut(
            id=result.id,
            quiz_id=quiz.id,
            score=correct_count,
            total=total,
            created_at=result.created_at,
            review=review,
        )

    async def list_attempts(self, quiz_id: int) -> list[TestResult]:
        await self.get_quiz(quiz_id)
        result = await self.session.execute(
            select(TestResult)
            .where(
                TestResult.test_id == quiz_id,
                TestResult.user_id == self.user.id,
            )
            .order_by(TestResult.created_at.desc())
        )
        return list(result.scalars().all())

    async def get_attempt(self, attempt_id: int) -> AttemptOut:
        """Полный разбор попытки (режим разбора ошибок)."""
        result = await self.session.execute(
            select(TestResult).where(
                TestResult.id == attempt_id,
                TestResult.user_id == self.user.id,
            )
        )
        attempt = result.scalar_one_or_none()
        if attempt is None:
            raise NotFoundError("Попытка не найдена.")
        quiz = await self.get_quiz(attempt.test_id)
        questions = {
            q.id: q for q in quiz.questions
        }

        by_position = sorted(quiz.questions, key=lambda x: x.position)
        review: list[QuestionReview] = []
        stored = {row.get("question_id"): row for row in attempt.answers}

        for q in by_position:
            row = stored.get(q.id, {})
            given = row.get("user_answer")
            is_choice = bool(q.options)
            if is_choice:
                correct_value: str | int = int(q.correct_answer)
                your = _safe_int(given)
                ok = row.get("is_correct", False)
            else:
                correct_value = q.correct_answer
                your = given if isinstance(given, str) else None
                ok = row.get("is_correct", False)

            review.append(
                QuestionReview(
                    id=f"q{q.position + 1}",
                    question=q.question,
                    type="choice" if is_choice else "text",
                    your_answer=your,
                    correct_answer=correct_value,
                    correct=bool(ok),
                    explanation=q.explanation,
                    options=q.options or None,
                )
            )

        return AttemptOut(
            id=attempt.id,
            quiz_id=attempt.test_id,
            score=attempt.correct_count,
            total=attempt.total_count,
            created_at=attempt.created_at,
            review=review,
        )
