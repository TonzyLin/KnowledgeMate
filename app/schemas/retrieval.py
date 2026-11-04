
from pydantic import BaseModel, Field


class RetrievalDebugRequest(BaseModel):
    query: str = Field(
        min_length=1,
        max_length=10000,
        strip_whitespace=True,
    )

    top_k: int = Field(
        default=10,
        ge=1,
        le=50,
    )

    min_similarity: float = Field(
        default=0.60,
        ge=0.0,
        le=1.0,
    )

    rerank_top_n: int = Field(
        default=5,
        ge=1,
        le=50,
    )


class RetrievalResult(BaseModel):
    id: str | None = None
    content: str
    metadata: dict = Field(default_factory=dict)

    distance: float | None = None
    similarity: float | None = None
    keyword_score: float | None = None
    hybrid_score: float | None = None

    rerank_score: float | None = None
    rerank_rank: int | None = None

    original_rank: int | None = None


class RetrievalDebugResponse(BaseModel):
    query: str
    retrieved_count: int
    reranked_count: int
    results: list[RetrievalResult] = Field(default_factory=list)
