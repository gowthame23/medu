"""add_lent_loans_and_grace_ledger

Friend loans and the private grace ledger:
- liabilities_vault gets direction (BORROWED / LENT), counterparty_name,
  due_date and a late fee rule (late_fee_type, late_fee_amount).
  Existing loans become BORROWED with no late fee.
- new table loan_settlements: one write-once row per settled loan with the
  days late and the late fee calculated, waived and charged.

Revision ID: c4d5e6f7a8b9
Revises: b7c1d2e3f4a5
Create Date: 2026-12-26 18:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c4d5e6f7a8b9'
down_revision: Union[str, Sequence[str], None] = 'b7c1d2e3f4a5'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    with op.batch_alter_table('liabilities_vault', schema=None) as batch_op:
        batch_op.add_column(
            sa.Column('direction', sa.String(length=10), server_default=sa.text("'BORROWED'"), nullable=False)
        )
        batch_op.add_column(sa.Column('counterparty_name', sa.String(length=100), nullable=True))
        batch_op.add_column(sa.Column('due_date', sa.Date(), nullable=True))
        batch_op.add_column(
            sa.Column('late_fee_type', sa.String(length=10), server_default=sa.text("'NONE'"), nullable=False)
        )
        batch_op.add_column(
            sa.Column('late_fee_amount', sa.Numeric(precision=14, scale=2), server_default=sa.text('0'), nullable=False)
        )
        batch_op.create_check_constraint('ck_loan_direction', "direction IN ('BORROWED', 'LENT')")
        batch_op.create_check_constraint(
            'ck_loan_late_fee_type', "late_fee_type IN ('NONE', 'PER_DAY', 'PER_MONTH')"
        )
        batch_op.create_check_constraint('ck_loan_late_fee_non_negative', 'late_fee_amount >= 0')

    op.create_table('loan_settlements',
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('loan_id', sa.Uuid(), nullable=False),
    sa.Column('direction', sa.String(length=10), nullable=False),
    sa.Column('counterparty_name', sa.String(length=100), nullable=True),
    sa.Column('due_date', sa.Date(), nullable=True),
    sa.Column('paid_date', sa.Date(), nullable=False),
    sa.Column('days_late', sa.Integer(), nullable=False),
    sa.Column('principal_settled', sa.Numeric(precision=14, scale=2), nullable=False),
    sa.Column('calculated_late_fee', sa.Numeric(precision=14, scale=2), nullable=False),
    sa.Column('waived_fee', sa.Numeric(precision=14, scale=2), nullable=False),
    sa.Column('charged_late_fee', sa.Numeric(precision=14, scale=2), nullable=False),
    sa.Column('total_collected', sa.Numeric(precision=14, scale=2), nullable=False),
    sa.Column('settlement_mode', sa.String(length=20), nullable=False),
    sa.Column('note', sa.String(length=300), nullable=True),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.CheckConstraint('days_late >= 0', name='ck_settlement_days_late'),
    sa.CheckConstraint(
        'calculated_late_fee >= 0 AND waived_fee >= 0 AND charged_late_fee >= 0',
        name='ck_settlement_fees_non_negative',
    ),
    sa.CheckConstraint('waived_fee + charged_late_fee = calculated_late_fee', name='ck_settlement_fees_add_up'),
    sa.CheckConstraint(
        "settlement_mode IN ('ON_TIME', 'CHARGED', 'WAIVED_FULL', 'WAIVED_PARTIAL')",
        name='ck_settlement_mode',
    ),
    sa.ForeignKeyConstraint(['loan_id'], ['liabilities_vault.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('loan_id', name='uq_loan_settlement_loan')
    )
    op.create_index(op.f('ix_loan_settlements_user_id'), 'loan_settlements', ['user_id'], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f('ix_loan_settlements_user_id'), table_name='loan_settlements')
    op.drop_table('loan_settlements')
    with op.batch_alter_table('liabilities_vault', schema=None) as batch_op:
        batch_op.drop_constraint('ck_loan_late_fee_non_negative', type_='check')
        batch_op.drop_constraint('ck_loan_late_fee_type', type_='check')
        batch_op.drop_constraint('ck_loan_direction', type_='check')
        batch_op.drop_column('late_fee_amount')
        batch_op.drop_column('late_fee_type')
        batch_op.drop_column('due_date')
        batch_op.drop_column('counterparty_name')
        batch_op.drop_column('direction')
