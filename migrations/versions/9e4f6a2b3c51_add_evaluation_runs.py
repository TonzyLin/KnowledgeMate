"""add evaluation runs

Revision ID: 9e4f6a2b3c51
Revises: 8d9e4f6a2b31
"""

from alembic import op
import sqlalchemy as sa


revision = "9e4f6a2b3c51"
down_revision = "8d9e4f6a2b31"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "evaluation_runs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "dataset_id",
            sa.String(36),
            sa.ForeignKey(
                "evaluation_datasets.id",
                ondelete="CASCADE",
            ),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            sa.String(36),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.String(20),
            nullable=False,
            server_default="completed",
        ),
        sa.Column("parameters", sa.JSON(), nullable=False),
        sa.Column("summary", sa.JSON(), nullable=False),
        sa.Column(
            "question_count",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
        ),
    )

    op.create_index(
        "ix_evaluation_runs_dataset_id",
        "evaluation_runs",
        ["dataset_id"],
    )

    op.create_index(
        "ix_evaluation_runs_user_id",
        "evaluation_runs",
        ["user_id"],
    )

    op.create_table(
        "evaluation_run_items",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "run_id",
            sa.String(36),
            sa.ForeignKey(
                "evaluation_runs.id",
                ondelete="CASCADE",
            ),
            nullable=False,
        ),
        sa.Column(
            "question_id",
            sa.String(36),
            sa.ForeignKey(
                "evaluation_questions.id",
                ondelete="CASCADE",
            ),
            nullable=False,
        ),
        sa.Column(
            "retrieval_metrics",
            sa.JSON(),
            nullable=False,
        ),
        sa.Column(
            "reranked_metrics",
            sa.JSON(),
            nullable=False,
        ),
        sa.Column(
            "retrieved_results",
            sa.JSON(),
            nullable=False,
        ),
        sa.Column(
            "reranked_results",
            sa.JSON(),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
        ),
    )

    op.create_index(
        "ix_evaluation_run_items_run_id",
        "evaluation_run_items",
        ["run_id"],
    )

    op.create_index(
        "ix_evaluation_run_items_question_id",
        "evaluation_run_items",
        ["question_id"],
    )


def downgrade():
    op.drop_index(
        "ix_evaluation_run_items_question_id",
        table_name="evaluation_run_items",
    )
    op.drop_index(
        "ix_evaluation_run_items_run_id",
        table_name="evaluation_run_items",
    )
    op.drop_table("evaluation_run_items")

    op.drop_index(
        "ix_evaluation_runs_user_id",
        table_name="evaluation_runs",
    )
    op.drop_index(
        "ix_evaluation_runs_dataset_id",
        table_name="evaluation_runs",
    )
    op.drop_table("evaluation_runs")