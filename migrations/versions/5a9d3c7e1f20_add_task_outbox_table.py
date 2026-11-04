"""add task_outbox table

Revision ID: 5a9d3c7e1f20
Revises: 4e8c2f1a9b30
"""

from alembic import op
import sqlalchemy as sa


revision = "5a9d3c7e1f20"
down_revision = "4e8c2f1a9b30"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "task_outbox",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column(
            "task_id",
            sa.String(length=36),
            sa.ForeignKey(
                "document_tasks.task_id",
                ondelete="CASCADE",
            ),
            nullable=False,
        ),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("file_path", sa.Text(), nullable=False),
        sa.Column(
            "status",
            sa.String(length=20),
            nullable=False,
            server_default="pending",
        ),
        sa.Column(
            "attempts",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "published_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )

    op.create_index(
        "ix_task_outbox_task_id",
        "task_outbox",
        ["task_id"],
        unique=True,
    )

    op.create_index(
        "ix_task_outbox_status",
        "task_outbox",
        ["status"],
    )


def downgrade():
    op.drop_index(
        "ix_task_outbox_status",
        table_name="task_outbox",
    )

    op.drop_index(
        "ix_task_outbox_task_id",
        table_name="task_outbox",
    )

    op.drop_table("task_outbox")