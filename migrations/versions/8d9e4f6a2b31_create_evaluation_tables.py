"""create evaluation tables

Revision ID: 8d9e4f6a2b31
Revises: 7c8f3a2d1e50
"""

from alembic import op
import sqlalchemy as sa


revision = "8d9e4f6a2b31"
down_revision = "7c8f3a2d1e50"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "evaluation_datasets",
        sa.Column(
            "id",
            sa.String(length=36),
            primary_key=True,
        ),
        sa.Column(
            "user_id",
            sa.String(length=36),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "name",
            sa.String(length=200),
            nullable=False,
        ),
        sa.Column(
            "description",
            sa.Text(),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
        ),
    )

    op.create_index(
        "ix_evaluation_datasets_user_id",
        "evaluation_datasets",
        ["user_id"],
    )

    op.create_table(
        "evaluation_questions",
        sa.Column(
            "id",
            sa.String(length=36),
            primary_key=True,
        ),
        sa.Column(
            "dataset_id",
            sa.String(length=36),
            sa.ForeignKey(
                "evaluation_datasets.id",
                ondelete="CASCADE",
            ),
            nullable=False,
        ),
        sa.Column(
            "question",
            sa.Text(),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
        ),
    )

    op.create_index(
        "ix_evaluation_questions_dataset_id",
        "evaluation_questions",
        ["dataset_id"],
    )

    op.create_table(
        "evaluation_relevance_labels",
        sa.Column(
            "id",
            sa.String(length=36),
            primary_key=True,
        ),
        sa.Column(
            "question_id",
            sa.String(length=36),
            sa.ForeignKey(
                "evaluation_questions.id",
                ondelete="CASCADE",
            ),
            nullable=False,
        ),
        sa.Column(
            "chunk_id",
            sa.String(length=255),
            nullable=False,
        ),
        sa.Column(
            "document_id",
            sa.String(length=36),
            nullable=True,
        ),
        sa.Column(
            "relevance_grade",
            sa.Integer(),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
        ),
        sa.UniqueConstraint(
            "question_id",
            "chunk_id",
            name="uq_evaluation_question_chunk",
        ),
        sa.CheckConstraint(
            "relevance_grade >= 0 AND relevance_grade <= 3",
            name="ck_evaluation_relevance_grade",
        ),
    )

    op.create_index(
        "ix_evaluation_relevance_labels_question_id",
        "evaluation_relevance_labels",
        ["question_id"],
    )


def downgrade():
    op.drop_index(
        "ix_evaluation_relevance_labels_question_id",
        table_name="evaluation_relevance_labels",
    )

    op.drop_table("evaluation_relevance_labels")

    op.drop_index(
        "ix_evaluation_questions_dataset_id",
        table_name="evaluation_questions",
    )

    op.drop_table("evaluation_questions")

    op.drop_index(
        "ix_evaluation_datasets_user_id",
        table_name="evaluation_datasets",
    )

    op.drop_table("evaluation_datasets")