"""add index on document_tasks.document_id

Revision ID: e5f7a9b2c4d6
Revises: d4e6f8a1b2c3
Create Date: 2026-12-01

为 document_tasks.document_id 补充索引，加速按 (user_id, document_id) 查询最新任务。
"""

from typing import Sequence, Union

from alembic import op


revision: str = "e5f7a9b2c4d6"
down_revision: Union[str, None] = "d4e6f8a1b2c3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_index(
        "ix_document_tasks_document_id",
        "document_tasks",
        ["document_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_document_tasks_document_id",
        table_name="document_tasks",
    )
