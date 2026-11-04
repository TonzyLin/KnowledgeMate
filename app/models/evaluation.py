import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    JSON,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


def utc_now():
    return datetime.now(timezone.utc)


class EvaluationDataset(Base):
    __tablename__ = "evaluation_datasets"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    user_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
        nullable=False,
    )

    questions: Mapped[list["EvaluationQuestion"]] = relationship(
        back_populates="dataset",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="EvaluationQuestion.created_at",
    )

    runs: Mapped[list["EvaluationRun"]] = relationship(
        back_populates="dataset",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="EvaluationRun.created_at.desc()",
    )


class EvaluationQuestion(Base):
    __tablename__ = "evaluation_questions"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    dataset_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("evaluation_datasets.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    question: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False,
    )

    dataset: Mapped["EvaluationDataset"] = relationship(
        back_populates="questions",
    )
    relevance_labels: Mapped[list["EvaluationRelevanceLabel"]] = relationship(
        back_populates="question",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    run_items: Mapped[list["EvaluationRunItem"]] = relationship(
        back_populates="question",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class EvaluationRelevanceLabel(Base):
    __tablename__ = "evaluation_relevance_labels"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    question_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("evaluation_questions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    chunk_id: Mapped[str] = mapped_column(String(255), nullable=False)
    document_id: Mapped[str | None] = mapped_column(
        String(36), nullable=True,
    )
    relevance_grade: Mapped[int] = mapped_column(
        Integer, nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False,
    )

    question: Mapped["EvaluationQuestion"] = relationship(
        back_populates="relevance_labels",
    )

    __table_args__ = (
        UniqueConstraint(
            "question_id",
            "chunk_id",
            name="uq_evaluation_question_chunk",
        ),
    )


class EvaluationRun(Base):
    """一次完整的评估执行记录。"""

    __tablename__ = "evaluation_runs"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    dataset_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("evaluation_datasets.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="completed",
    )
    parameters: Mapped[dict] = mapped_column(
        JSON, nullable=False,
    )
    summary: Mapped[dict] = mapped_column(
        JSON, nullable=False,
    )
    question_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False,
    )

    dataset: Mapped["EvaluationDataset"] = relationship(
        back_populates="runs",
    )
    items: Mapped[list["EvaluationRunItem"]] = relationship(
        back_populates="run",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="EvaluationRunItem.created_at",
    )


class EvaluationRunItem(Base):
    """一次评估中，单个问题的检索结果和指标。"""

    __tablename__ = "evaluation_run_items"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    run_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("evaluation_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    question_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("evaluation_questions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    retrieval_metrics: Mapped[dict] = mapped_column(
        JSON, nullable=False,
    )
    reranked_metrics: Mapped[dict] = mapped_column(
        JSON, nullable=False,
    )
    retrieved_results: Mapped[list] = mapped_column(
        JSON, nullable=False,
    )
    reranked_results: Mapped[list] = mapped_column(
        JSON, nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False,
    )

    run: Mapped["EvaluationRun"] = relationship(
        back_populates="items",
    )
    question: Mapped["EvaluationQuestion"] = relationship(
        back_populates="run_items",
    )