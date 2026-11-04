
"""add document task lease

Revision ID: 6b7e2f9a1c40
Revises: 5a9d3c7e1f20
"""

from alembic import op
import sqlalchemy as sa


revision = "6b7e2f9a1c40"
down_revision = "5a9d3c7e1f20"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "document_tasks",
        sa.Column(
            "lease_expires_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )

    op.create_index(
        "ix_document_tasks_lease_expires_at",
        "document_tasks",
        ["lease_expires_at"],
        unique=False,
    )


def downgrade():
    op.drop_index(
        "ix_document_tasks_lease_expires_at",
        table_name="document_tasks",
    )

    op.drop_column(
        "document_tasks",
        "lease_expires_at",
    )
