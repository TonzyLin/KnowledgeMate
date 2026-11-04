"""add document_tasks table

Revision ID: 4e8c2f1a9b30
Revises: 3dab7006ad68
"""

from alembic import op
import sqlalchemy as sa


revision = "4e8c2f1a9b30"
down_revision = "3dab7006ad68"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "document_tasks",
        sa.Column("task_id", sa.String(length=36), primary_key=True),
        sa.Column(
            "user_id",
            sa.String(length=36),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("file_name", sa.String(length=255), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("document_id", sa.String(length=36), nullable=True),
        sa.Column("chunk_count", sa.Integer(), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
        ),
        sa.Column(
            "started_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
        sa.Column(
            "finished_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
        ),
    )

    op.create_index(
        "ix_document_tasks_user_id",
        "document_tasks",
        ["user_id"],
    )

    op.create_index(
        "ix_document_tasks_status",
        "document_tasks",
        ["status"],
    )


def downgrade():
    op.drop_index(
        "ix_document_tasks_status",
        table_name="document_tasks",
    )
    op.drop_index(
        "ix_document_tasks_user_id",
        table_name="document_tasks",
    )
    op.drop_table("document_tasks")