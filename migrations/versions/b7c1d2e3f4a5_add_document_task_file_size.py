"""add document task file_size

Revision ID: b7c1d2e3f4a5
Revises: 9e4f6a2b3c51
Create Date: 2026-11-03

为 document_tasks 增加可空的 file_size，用于知识库列表展示文件大小。
该字段可空，兼容已有任务数据，不修改、不删除任何现有数据。
"""

from alembic import op
import sqlalchemy as sa


revision = "b7c1d2e3f4a5"
down_revision = "9e4f6a2b3c51"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "document_tasks",
        sa.Column(
            "file_size",
            sa.BigInteger(),
            nullable=True,
        ),
    )


def downgrade() -> None:
    op.drop_column("document_tasks", "file_size")
