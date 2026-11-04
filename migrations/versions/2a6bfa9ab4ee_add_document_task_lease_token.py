
"""add document task lease token

Revision ID: 7c8f3a2d1e50
Revises: 6b7e2f9a1c40
"""

from alembic import op
import sqlalchemy as sa


revision = "7c8f3a2d1e50"
down_revision = "6b7e2f9a1c40"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "document_tasks",
        sa.Column(
            "lease_token",
            sa.String(length=36),
            nullable=True,
        ),
    )

    op.create_index(
        "ix_document_tasks_lease_token",
        "document_tasks",
        ["lease_token"],
        unique=False,
    )


def downgrade():
    op.drop_index(
        "ix_document_tasks_lease_token",
        table_name="document_tasks",
    )

    op.drop_column(
        "document_tasks",
        "lease_token",
    )
