
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints


class ChatRequest(BaseModel):
    question: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=10000),
    ]

    conversation_id: str | None = None

    top_k: int = Field(
        default=5,
        ge=1,
        le=20,
    )


class SourceResponse(BaseModel):
    citation_id: int | None = None
    citation: str | None = None
    chunk_id: str | None = None
    document_id: str | None = None
    version: int | str | None = None
    file_name: str | None = None
    content: str | None = None
    similarity: float | None = None
    keyword_score: float | None = None
    hybrid_score: float | None = None
    rerank_score: float | None = None
    rerank_rank: int | None = None

    # 原文定位信息（旧数据可能为空，前端需优雅兜底）
    chunk_index: int | None = None
    page_number: int | None = None
    paragraph_index: int | None = None
    char_start: int | None = None
    char_end: int | None = None
    section_path: str | None = None


class ChatResponse(BaseModel):
    answer: str

    conversation_id: str | None = None

    sources: list[SourceResponse] = Field(
        default_factory=list,
    )

    # 依据约束与可解释性（§5.5）
    grounded: bool = True
    no_evidence: bool = False
    invalid_citations: list[int] = Field(default_factory=list)

    # 查询改写与检索过程（仅在需要时可读）
    query_rewrite: dict = Field(default_factory=dict)
    retrieval_stats: dict = Field(default_factory=dict)


class ChatHistoryResponse(BaseModel):
    conversation_id: str

    messages: list[dict] = Field(
        default_factory=list,
    )
