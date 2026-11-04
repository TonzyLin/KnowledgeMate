"""add document_files table

Revision ID: c1d4e7f9a2b3
Revises: b7c1d2e3f4a5
Create Date: 2026-11-03

新增文档版本与原始文件位置的映射表，用于「打开原文」。
所有字段均允许在旧数据上为空缺（旧文档不会有记录），
因此对现有数据完全向前兼容。
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "c1d4e7f9a2b3"
down_revision: Union[str, None] = "b7c1d2e3f4a5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "document_files",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("document_id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("file_name", sa.String(length=255), nullable=False),
        sa.Column("file_size", sa.BigInteger(), nullable=True),
        sa.Column("storage_path", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "document_id",
            "version",
            name="uq_document_files_document_version",
        ),
    )

    op.create_index(
        "ix_document_files_document_id",
        "document_files",
        ["document_id"],
    )
    op.create_index(
        "ix_document_files_user_id",
        "document_files",
        ["user_id"],
    )
    op.create_index(
        "ix_document_files_created_at",
        "document_files",
        ["created_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_document_files_created_at",
        table_name="document_files",
    )
    op.drop_index(
        "ix_document_files_user_id",
        table_name="document_files",
    )
    op.drop_index(
        "ix_document_files_document_id",
        table_name="document_files",
    )
    op.drop_table("document_files")
