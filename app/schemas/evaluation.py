from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints


class EvaluationDatasetCreate(BaseModel):
    name: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=200),
    ]

    description: str | None = Field(
        default=None,
        max_length=5000,
    )


class EvaluationDatasetUpdate(BaseModel):
    name: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=200),
    ] | None = None

    description: str | None = Field(
        default=None,
        max_length=5000,
    )


class EvaluationDatasetResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    description: str | None
    created_at: datetime
    updated_at: datetime
    question_count: int = 0


class EvaluationQuestionCreate(BaseModel):
    question: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=10000),
    ]


class EvaluationQuestionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    dataset_id: str
    question: str
    created_at: datetime


class RelevanceLabelCreate(BaseModel):
    chunk_id: str = Field(
        min_length=1,
        max_length=255,
    )

    document_id: str | None = Field(
        default=None,
        max_length=36,
    )

    relevance_grade: int = Field(
        ge=0,
        le=3,
    )


class RelevanceLabelResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    question_id: str
    chunk_id: str
    document_id: str | None
    relevance_grade: int
    created_at: datetime


class EvaluationQuestionDetailResponse(BaseModel):
    id: str
    dataset_id: str
    question: str
    created_at: datetime
    relevance_labels: list[RelevanceLabelResponse] = Field(
        default_factory=list,
    )


class EvaluationDatasetDetailResponse(BaseModel):
    id: str
    name: str
    description: str | None
    created_at: datetime
    updated_at: datetime
    questions: list[EvaluationQuestionDetailResponse] = Field(
        default_factory=list,
    )

class EvaluationQuestionUpdate(BaseModel):
    question: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=10000),
    ]


class RelevanceLabelUpdate(BaseModel):
    relevance_grade: int = Field(ge=0, le=3)


# ============================================================
# 导入 / 导出
# ============================================================


class DatasetImportLabel(BaseModel):
    """导入文件中的单条相关性标注。"""

    chunk_id: str = Field(min_length=1, max_length=255)

    document_id: str | None = Field(default=None, max_length=36)

    relevance_grade: int = Field(ge=0, le=3)


class DatasetImportQuestion(BaseModel):
    question: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=10000),
    ]

    labels: list[DatasetImportLabel] = Field(default_factory=list)


class DatasetImportRequest(BaseModel):
    """数据集导入结构，与导出结构保持一致以便往返。"""

    name: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=200),
    ]

    description: str | None = Field(
        default=None,
        max_length=5000,
    )

    questions: list[DatasetImportQuestion] = Field(
        default_factory=list,
        max_length=2000,
    )


class DatasetImportResponse(BaseModel):
    dataset_id: str
    name: str
    question_count: int
    label_count: int
    warnings: list[str] = Field(default_factory=list)


class DatasetExportQuestion(BaseModel):
    question: str
    labels: list[DatasetImportLabel] = Field(default_factory=list)


class DatasetExportResponse(BaseModel):
    version: int = 1
    name: str
    description: str | None
    exported_at: datetime
    questions: list[DatasetExportQuestion] = Field(default_factory=list)


class EvaluationMetricDefinition(BaseModel):
    key: str
    name: str
    description: str
    formula: str
    range: str


class EvaluationMetricDefinitionsResponse(BaseModel):
    k_note: str
    metrics: list[EvaluationMetricDefinition] = Field(
        default_factory=list,
    )
