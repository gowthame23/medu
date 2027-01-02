"""add optional paid_time to bills

Revision ID: h9c0d1e2f3a4
Revises: g8b9c0d1e2f3
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "h9c0d1e2f3a4"
down_revision: Union[str, Sequence[str], None] = "g8b9c0d1e2f3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("upcoming_radars", schema=None) as batch_op:
        batch_op.add_column(sa.Column("paid_time", sa.String(length=5), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("upcoming_radars", schema=None) as batch_op:
        batch_op.drop_column("paid_time")
