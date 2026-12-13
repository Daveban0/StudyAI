"""Эндпоинты конспектов: CRUD, поиск, ИИ-суммаризация, экспорт в PDF."""
from __future__ import annotations

import logging

from fastapi import APIRouter, Response, status
from fastapi.responses import Response as RawResponse

from app.api.dependencies import CurrentUser, DbDep
from app.core.exceptions import ExternalServiceError
from app.schemas.notes import (
    NoteIn,
    NoteListItem,
    NoteOut,
    NoteUpdateIn,
    SummarizeIn,
    SummarizeOut,
)
from app.services.notes import NoteService
from app.utils.pdf_export import export_note_pdf

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/notes", tags=["notes"])


def _list_item(note) -> NoteListItem:  # type: ignore[no-untyped-def]
    plain = note.content[:200].replace("\n", " ").strip()
    return NoteListItem(
        id=note.id,
        title=note.title,
        subject=note.subject,
        excerpt=plain,
        updated_at=note.updated_at,
    )


@router.get("", response_model=list[NoteListItem], summary="Список конспектов")
async def list_notes(
    user: CurrentUser,
    db: DbDep,
    search: str | None = None,
    subject: str | None = None,
) -> list[NoteListItem]:
    service = NoteService(db, user)
    notes = await service.list_notes(search=search, subject=subject)
    return [_list_item(n) for n in notes]


@router.post(
    "",
    response_model=NoteOut,
    status_code=status.HTTP_201_CREATED,
    summary="Создать конспект",
)
async def create_note(
    payload: NoteIn, user: CurrentUser, db: DbDep
) -> NoteOut:
    service = NoteService(db, user)
    note = await service.create_note(
        title=payload.title, content=payload.content, subject=payload.subject
    )
    return NoteOut.model_validate(note)


@router.post(
    "/summarize",
    response_model=SummarizeOut,
    summary="Сделать краткий конспект из текста (ИИ)",
)
async def summarize(
    payload: SummarizeIn, user: CurrentUser, db: DbDep
) -> SummarizeOut:
    service = NoteService(db, user)
    result = await service.summarize(payload.text)
    return SummarizeOut(**result)


@router.get("/{note_id}", response_model=NoteOut, summary="Конспект")
async def get_note(note_id: int, user: CurrentUser, db: DbDep) -> NoteOut:
    service = NoteService(db, user)
    note = await service.get_note(note_id)
    return NoteOut.model_validate(note)


@router.patch("/{note_id}", response_model=NoteOut, summary="Изменить конспект")
async def update_note(
    note_id: int, payload: NoteUpdateIn, user: CurrentUser, db: DbDep
) -> NoteOut:
    service = NoteService(db, user)
    note = await service.update_note(
        note_id,
        title=payload.title,
        content=payload.content,
        subject=payload.subject,
        append=payload.append,
    )
    return NoteOut.model_validate(note)


@router.delete("/{note_id}", summary="Удалить конспект")
async def delete_note(
    note_id: int, user: CurrentUser, db: DbDep
) -> dict[str, str]:
    service = NoteService(db, user)
    await service.delete_note(note_id)
    return {"message": "Конспект удалён."}


@router.post(
    "/{note_id}/export-pdf",
    summary="Экспорт конспекта в PDF (кириллица, DejaVu)",
)
async def export_pdf(
    note_id: int, user: CurrentUser, db: DbDep
) -> RawResponse:
    service = NoteService(db, user)
    note = await service.get_note(note_id)
    try:
        pdf_bytes = export_note_pdf(
            title=note.title,
            content=note.content,
            subject=note.subject,
            author=user.name,
        )
    except RuntimeError:
        logger.error("PDF-экспорт недоступен: DejaVu-шрифт не найден")
        raise ExternalServiceError(
            "PDF-экспорт временно недоступен: на сервере не найден шрифт."
        )
    filename = f"note-{note.id}.pdf"
    return RawResponse(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
        },
    )
