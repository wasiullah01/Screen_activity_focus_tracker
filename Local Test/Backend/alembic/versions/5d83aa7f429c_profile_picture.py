"""add user profile pictures

Revision ID: 5d83aa7f429c
Revises: 74715d0ae1d3
Create Date: 2026-12-23 00:56:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "5d83aa7f429c"
down_revision: Union[str, Sequence[str], None] = "74715d0ae1d3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("users", sa.Column("profile_picture_path", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "profile_picture_path")
