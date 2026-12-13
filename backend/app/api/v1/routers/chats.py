"""Эндпоинты чата ИИ-репетитора: сессии, история, потоковый ответ (SSE)."""
from __future__ import annotations

import logging

from fastapi import APIRouter, Response, status
from fastapi.responses import StreamingResponse

from app.api.dependencies import CurrentUser, DbDep
from app.core.exceptions import NotFoundError
from app.schemas.chats import (
    MessageOut,
    MessagesOut,
    SendMessageIn,
    SessionIn,
    SessionOut,
    SessionUpdateIn,
)
from app.services.ai import (
    TutorService,
    create_provider,
    get_ai_config,
    require_chat_configured,
    sse_event,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/chats", tags=["chats"])


def _session_out(session, message_count: int = 0) -> SessionOut:  # type: ignore[no-untyped-def]
    return SessionOut(
        id=session.id,
        title=session.title,
        subject=session.subject,
        mode=session.mode,
        message_count=message_count,
        created_at=session.created_at,
        updated_at=session.updated_at,
    )


# ======================== Сессии ========================
@router.get("/sessions", response_model=list[SessionOut], summary="Список диалогов")
async def list_sessions(
    user: CurrentUser,
    db: DbDep,
    subject: str | None = None,
) -> list[SessionOut]:
    service = TutorService(db, user)
    rows = await service.list_sessions(subject=subject)
    return [_session_out(s, count) for s, count in rows]


@router.post(
    "/sessions",
    response_model=SessionOut,
    status_code=status.HTTP_201_CREATED,
    summary="Создать диалог",
)
async def create_session(
    payload: SessionIn, user: CurrentUser, db: DbDep
) -> SessionOut:
    service = TutorService(db, user)
    session = await service.create_session(
        title=payload.title, subject=payload.subject, mode=payload.mode
    )
    return _session_out(session)


@router.patch(
    "/sessions/{session_id}",
    response_model=SessionOut,
    summary="Переименовать/изменить диалог",
)
async def update_session(
    session_id: int,
    payload: SessionUpdateIn,
    user: CurrentUser,
    db: DbDep,
) -> SessionOut:
    service = TutorService(db, user)
    fields = payload.model_dump(exclude_unset=True)
    session = await service.update_session(session_id, **fields)
    return _session_out(session)


@router.delete(
    "/sessions/{session_id}",
    status_code=status.HTTP_200_OK,
    summary="Удалить диалог",
)
async def delete_session(
    session_id: int, user: CurrentUser, db: DbDep
) -> dict[str, str]:
    service = TutorService(db, user)
    await service.delete_session(session_id)
    return {"message": "Диалог удалён."}


# ======================== Сообщения ========================
@router.get(
    "/sessions/{session_id}/messages",
    response_model=MessagesOut,
    summary="История диалога",
)
async def list_messages(
    session_id: int, user: CurrentUser, db: DbDep
) -> MessagesOut:
    service = TutorService(db, user)
    messages = await service.list_messages(session_id)
    return MessagesOut(
        items=[MessageOut.model_validate(m) for m in messages]
    )


@router.delete(
    "/sessions/{session_id}/messages",
    summary="Очистить историю диалога",
)
async def clear_messages(
    session_id: int, user: CurrentUser, db: DbDep
) -> dict[str, str]:
    service = TutorService(db, user)
    cleared = await service.clear_messages(session_id)
    return {"message": f"Удалено сообщений: {cleared}."}


# ======================== Отправка (SSE) ========================
@router.post(
    "/sessions/{session_id}/messages",
    summary="Отправить сообщение и получить ответ ИИ (SSE)",
)
async def send_message(
    session_id: int,
    payload: SendMessageIn,
    user: CurrentUser,
    db: DbDep,
    response: Response,
) -> StreamingResponse:
    """Потоковый ответ ИИ (text/event-stream).

    События: delta / math_warning / done / error.
    """
    service = TutorService(db, user)

    # Предварительные проверки ДО старта потока (честные HTTP-ошибки)
    await service.ensure_session(session_id)
    config = await get_ai_config(db, "chat")
    require_chat_configured(config)
    await service.check_quota()

    provider = create_provider(config)

    async def event_stream():
        try:
            async for event in service.stream_reply(
                session_id,
                payload.content,
                payload.mode,
                payload.subject,
                provider=provider,
                model=config.model or "",
                temperature=config.temperature,
                max_tokens=config.max_tokens,
            ):
                yield sse_event(event)
        finally:
            await provider.aclose()

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",  # Nginx: без буферизации SSE
        },
    )
