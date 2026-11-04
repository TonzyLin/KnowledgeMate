from datetime import datetime

from pydantic import BaseModel, Field, ConfigDict


class EvaluationRunRequest(BaseModel):
    top_k: int = Field(default=10, ge=1, le=50)

    min_similarity: float = Field(
        default=0.35,
        ge=0.0,
        le=1.0,
    )

    rerank_top_n: int = Field(
        default=5,
        ge=1,
        le=50,
    )

    metric_k: int = Field(
        default=5,
        ge=1,
        le=50,
    )


class EvaluationRunResponse(BaseModel):
    id: str
    dataset_id: str
    status: str
    parameters: dict
    summary: dict
    question_count: int
    created_at: datetime


class EvaluationRunItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    run_id: str
    question_id: str
    retrieval_metrics: dict
    reranked_metrics: dict
    retrieved_results: list
    reranked_results: list
    created_at: datetime


class EvaluationRunDetailResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    dataset_id: str
    status: str
    parameters: dict
    summary: dict
    question_count: int
    created_at: datetime
    items: list[EvaluationRunItemResponse] = Field(
        default_factory=list,
    )

    # question_id -> 问题文本，便于前端直接展示与导出
    question_map: dict[str, str] = Field(default_factory=dict)


class EvaluationRunReportResponse(BaseModel):
    """可导出的评估报告结构。"""

    version: int = 1
    generated_at: datetime
    run_id: str
    dataset_id: str
    dataset_name: str | None = None
    status: str
    parameters: dict
    summary: dict
    question_count: int
    created_at: datetime
    metric_definitions: list[dict] = Field(default_factory=list)
    questions: list[dict] = Field(default_factory=list)
    diagnosis_summary: dict = Field(default_factory=dict)