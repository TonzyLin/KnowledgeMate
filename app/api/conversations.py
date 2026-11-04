from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.session import get_db
from app.security.dependencies import get_current_user
from app.schemas.conversation import (
    ConversationCreateRequest,
    ConversationResponse,
    ConversationListResponse,
    ConversationHistoryResponse,
    ConversationUpdateRequest,
)
from app.services.conversation_service import ConversationService


router = APIRouter(
    prefix="/conversations",
    tags=["Conversations"],
)


@router.post(
    "",
    response_model=ConversationResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_conversation(
    request: ConversationCreateRequest,
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user),
):
    try:
        result = await ConversationService.create_conversation(
            db=db,
            user_id=user_id,
            title=request.title,
        )

        return result

    except Exception:
        await db.rollback()
        raise


@router.get(
    "",
    response_model=ConversationListResponse,
)
async def list_conversations(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user),
):
    conversations = await ConversationService.list_conversations(
        db=db,
        user_id=user_id,
        limit=limit,
        offset=offset,
    )

    return {
        "conversations": conversations,
    }


@router.get(
    "/{conversation_id}",
    response_model=ConversationHistoryResponse,
)
async def get_conversation_history(
    conversation_id: str,
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user),
):
    try:
        return await ConversationService.get_history(
            db=db,
            conversation_id=conversation_id,
            user_id=user_id,
        )

    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        )


@router.patch(
    "/{conversation_id}",
    response_model=ConversationResponse,
)
async def rename_conversation(
    conversation_id: str,
    request: ConversationUpdateRequest,
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user),
):
    """重命名会话（仅改标题）。"""
    title = (request.title or "").strip()

    if not title:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="会话标题不能为空",
        )

    try:
        return await ConversationService.update_conversation_title(
            db=db,
            conversation_id=conversation_id,
            user_id=user_id,
            title=title,
        )

    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        )


@router.delete(
    "/{conversation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_conversation(
    conversation_id: str,
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user),
):
    try:
        await ConversationService.delete_conversation(
            db=db,
            conversation_id=conversation_id,
            user_id=user_id,
        )

    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        )