"""add account active status

Revision ID: a4f6b298c3de
Revises: 5d83aa7f429c
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "a4f6b298c3de"
down_revision: Union[str, Sequence[str], None] = "5d83aa7f429c"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
    )


def downgrade() -> None:
    op.drop_column("users", "is_active")
