"""Эндпоинты тестов: шаблоны, генерация, прохождение, разбор ошибок."""
from __future__ import annotations

import logging

from fastapi import APIRouter, status

from app.api.dependencies import CurrentUser, DbDep
from app.schemas.quizzes import (
    AttemptIn,
    AttemptListItem,
    AttemptOut,
    QuizDetail,
    QuizGenerateIn,
    QuizOut,
    QuizTemplate,
)
from app.services.quizzes import QuizService

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/quizzes", tags=["quizzes"])


@router.get(
    "/templates",
    response_model=list[QuizTemplate],
    summary="Встроенные шаблоны генерации тестов",
)
async def templates() -> list[QuizTemplate]:
    from app.services.quizzes.service import TEMPLATES

    return [QuizTemplate(**t) for t in TEMPLATES]


@router.post(
    "/generate",
    response_model=QuizOut,
    status_code=status.HTTP_201_CREATED,
    summary="Сгенерировать тест (ИИ)",
)
async def generate(
    payload: QuizGenerateIn, user: CurrentUser, db: DbDep
) -> QuizOut:
    service = QuizService(db, user)
    quiz = await service.generate(payload)
    return service.to_out(quiz)


@router.get("", response_model=list[QuizOut], summary="Мои тесты")
async def list_quizzes(user: CurrentUser, db: DbDep) -> list[QuizOut]:
    service = QuizService(db, user)
    quizzes = await service.list_quizzes()
    return [service.to_out(q) for q in quizzes]


@router.get("/{quiz_id}", response_model=QuizDetail, summary="Тест (вопросы)")
async def get_quiz(quiz_id: int, user: CurrentUser, db: DbDep) -> QuizDetail:
    service = QuizService(db, user)
    quiz = await service.get_quiz(quiz_id)
    return service.detail(quiz)


@router.delete("/{quiz_id}", summary="Удалить тест")
async def delete_quiz(
    quiz_id: int, user: CurrentUser, db: DbDep
) -> dict[str, str]:
    service = QuizService(db, user)
    await service.delete_quiz(quiz_id)
    return {"message": "Тест удалён."}


@router.post(
    "/{quiz_id}/attempts",
    response_model=AttemptOut,
    status_code=status.HTTP_201_CREATED,
    summary="Сдать тест (оценка + разбор)",
)
async def submit_attempt(
    quiz_id: int, payload: AttemptIn, user: CurrentUser, db: DbDep
) -> AttemptOut:
    service = QuizService(db, user)
    return await service.submit_attempt(quiz_id, payload.answers)


@router.get(
    "/{quiz_id}/attempts",
    response_model=list[AttemptListItem],
    summary="Мои попытки по тесту",
)
async def list_attempts(
    quiz_id: int, user: CurrentUser, db: DbDep
) -> list[AttemptListItem]:
    service = QuizService(db, user)
    attempts = await service.list_attempts(quiz_id)
    return [
        AttemptListItem(
            id=a.id,
            score=a.correct_count,
            total=a.total_count,
            created_at=a.created_at,
        )
        for a in attempts
    ]


@router.get(
    "/attempts/{attempt_id}",
    response_model=AttemptOut,
    summary="Разбор попытки (режим разбора ошибок)",
)
async def get_attempt(
    attempt_id: int, user: CurrentUser, db: DbDep
) -> AttemptOut:
    service = QuizService(db, user)
    return await service.get_attempt(attempt_id)
