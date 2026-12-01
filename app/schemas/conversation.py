from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints


class ConversationCreateRequest(BaseModel):
    title: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=200),
    ] = "新对话"


class ConversationResponse(BaseModel):
    conversation_id: str
    title: str
    created_at: datetime
    updated_at: datetime


class ConversationUpdateRequest(BaseModel):
    """重命名会话。"""

    title: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=200),
    ]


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