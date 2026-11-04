from datetime import datetime

from pydantic import BaseModel, Field


class ConversationCreateRequest(BaseModel):
    title: str = Field(
        default="新对话",
        min_length=1,
        max_length=200,
        strip_whitespace=True,
    )


class ConversationResponse(BaseModel):
    conversation_id: str
    title: str
    created_at: datetime
    updated_at: datetime


class ConversationUpdateRequest(BaseModel):
    """重命名会话。"""

    title: str = Field(
        min_length=1,
        max_length=200,
        strip_whitespace=True,
    )


class ConversationListResponse(BaseModel):
    conversations: list[ConversationResponse]


class MessageResponse(BaseModel):
    message_id: str
    role: str
    content: str
    sources: list[dict] = Field(default_factory=list)
    sequence: int
    created_at: datetime


class ConversationHistoryResponse(BaseModel):
    conversation_id: str
    title: str
    messages: list[MessageResponse]