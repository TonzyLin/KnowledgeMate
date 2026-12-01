import json
import logging

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.session import get_db
from app.security.dependencies import get_current_user
from app.schemas.chat import ChatRequest, ChatResponse
from app.services.chat_service import ChatService


logger = logging.getLogger(__name__)

router = APIRouter(prefix="/chat", tags=["Chat"])


@router.post("", response_model=ChatResponse)
async def chat(
    request: ChatRequest,
    user_id: str = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """普通 RAG 问答，支持多轮会话。"""

    try:
        result = await ChatService.ask(
            db=db,
            question=request.question,
            user_id=user_id,
            top_k=request.top_k,
            conversation_id=request.conversation_id,
        )

        return ChatResponse(**result)

    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        )

    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(exc),
        )


@router.post("/stream")
async def chat_stream(
    request: ChatRequest,
    http_request: Request,
    user_id: str = Depends(get_current_user),
):
    """SSE 流式 RAG 问答，支持多轮会话与断连停止。"""

    async def event_generator():
        try:
            async for event in ChatService.ask_stream(
                db=None,
                question=request.question,
                user_id=user_id,
                top_k=request.top_k,
                conversation_id=request.conversation_id,
            ):
                if await http_request.is_disconnected():
                    logger.info("Chat SSE 客户端已断开，停止流式输出")
                    break

                yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"

        except Exception:
            logger.exception("Chat 流式执行异常")

            payload = {
                "type": "error",
                "error": {
                    "code": "CHAT_STREAM_ERROR",
                    "message": "流式问答处理失败，请稍后重试",
                },
            }
            yield f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )