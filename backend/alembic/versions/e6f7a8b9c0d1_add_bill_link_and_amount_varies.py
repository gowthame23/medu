"""add bill website_url and amount_varies

Revision ID: e6f7a8b9c0d1
Revises: d5e6f7a8b9c0
Create Date: 2027-01-02 10:40:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "e6f7a8b9c0d1"
down_revision: Union[str, Sequence[str], None] = "d5e6f7a8b9c0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("upcoming_radars", schema=None) as batch_op:
        batch_op.add_column(sa.Column("website_url", sa.String(length=500), nullable=True))
        batch_op.add_column(
            sa.Column(
                "amount_varies",
                sa.Boolean(),
                server_default=sa.false(),
                nullable=False,
            )
        )


def downgrade() -> None:
    with op.batch_alter_table("upcoming_radars", schema=None) as batch_op:
        batch_op.drop_column("amount_varies")
        batch_op.drop_column("website_url")
