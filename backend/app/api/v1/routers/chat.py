from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import enforce_chat_rate_limit, get_audit_log_service, get_chat_service, get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.chat import ChatRequest
from app.services.audit_log_service import AuditLogService
from app.services.chat_service import ChatService

router = APIRouter(prefix="/chat", tags=["chat"])


@router.post("/stream", dependencies=[Depends(enforce_chat_rate_limit)])
async def stream_chat(
    payload: ChatRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    chat: ChatService = Depends(get_chat_service),
    audit: AuditLogService = Depends(get_audit_log_service),
):
    """Server-Sent Events stream of the answer, terminated by a citations event.

    Why SSE over WebSocket: this is one-directional (server -> client) and
    SSE gets us auto-reconnect and plain-HTTP infra compatibility (works
    through the same nginx/ingress as everything else) for free.
    """
    session = await chat.get_or_create_session(
        organization_id=user.organization_id,
        user_id=user.id,
        repository_id=payload.repository_id,
        session_id=payload.session_id,
    )
    audit.record(
        organization_id=user.organization_id,
        user_id=user.id,
        action="chat.ask",
        resource_type="chat_session",
        resource_id=str(session.id),
        metadata={"question": payload.question[:500]},
    )

    async def event_stream():
        async for chunk in chat.stream_answer(session, payload.question):
            yield f"data: {chunk}\n\n"
        await db.commit()
        yield "event: done\ndata: {}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")
