import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Optional, List
from sqlalchemy import (
    String,
    Integer,
    Date,
    DateTime,
    Numeric,
    ForeignKey,
    CheckConstraint,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class LiabilitiesVault(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "liabilities_vault"
    __table_args__ = (
        CheckConstraint(
            "interest_rate >= 0 AND interest_rate <= 100", name="ck_rate_range"
        ),
        CheckConstraint("tenure_months > 0", name="ck_positive_tenure"),
        CheckConstraint("principal_amount > 0", name="ck_positive_principal"),
        CheckConstraint(
            "direction IN ('BORROWED', 'LENT')", name="ck_loan_direction"
        ),
        CheckConstraint(
            "late_fee_type IN ('NONE', 'PER_DAY', 'PER_MONTH')",
            name="ck_loan_late_fee_type",
        ),
        CheckConstraint("late_fee_amount >= 0", name="ck_loan_late_fee_non_negative"),
    )

    # 100% PRIVATE: user_id only, ZERO family_group_id
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    loan_name: Mapped[str] = mapped_column(String(100), nullable=False)
    principal_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    interest_rate: Mapped[Decimal] = mapped_column(
        Numeric(7, 4), nullable=False
    )  # Annual % e.g. 8.5000
    tenure_months: Mapped[int] = mapped_column(Integer, nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    monthly_emi: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(10), default="INR", nullable=False)
    deleted_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # BORROWED: money you owe (bank loan, EMI). LENT: money you gave someone.
    direction: Mapped[str] = mapped_column(
        String(10), default="BORROWED", server_default=text("'BORROWED'"), nullable=False
    )
    # The other person, e.g. "Rahul". Required for LENT loans.
    counterparty_name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    # Promised date for the money to come back (or to be paid back).
    due_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    # Late fee once due_date has passed: NONE, PER_DAY (amount x days late)
    # or PER_MONTH (amount x started 30-day periods late).
    late_fee_type: Mapped[str] = mapped_column(
        String(10), default="NONE", server_default=text("'NONE'"), nullable=False
    )
    late_fee_amount: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), default=Decimal("0.00"), server_default=text("0"), nullable=False
    )

    # Relationships
    payments: Mapped[List["LoanPayment"]] = relationship(
        "LoanPayment", back_populates="loan", cascade="all, delete-orphan"
    )
    prepayments: Mapped[List["LoanPrepayment"]] = relationship(
        "LoanPrepayment", back_populates="loan", cascade="all, delete-orphan"
    )


class LoanPayment(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "loan_payments"

    loan_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("liabilities_vault.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    payment_date: Mapped[date] = mapped_column(Date, nullable=False)
    principal_paid: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    interest_paid: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    remaining_balance: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)

    # Relationships
    loan: Mapped["LiabilitiesVault"] = relationship(
        "LiabilitiesVault", back_populates="payments"
    )


class LoanPrepayment(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "loan_prepayments"
    __table_args__ = (
        CheckConstraint("lump_sum_amount > 0", name="ck_positive_prepayment"),
    )

    loan_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("liabilities_vault.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    prepayment_date: Mapped[date] = mapped_column(Date, nullable=False)
    lump_sum_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    effect: Mapped[str] = mapped_column(
        String(20), default="REDUCE_TENURE", nullable=False
    )  # REDUCE_TENURE, REDUCE_EMI

    # Relationships
    loan: Mapped["LiabilitiesVault"] = relationship(
        "LiabilitiesVault", back_populates="prepayments"
    )


class LoanSettlement(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """
    One row when a loan is marked paid: how late it was and how much late
    fee was charged or waived. Written once, never edited.
    """

    __tablename__ = "loan_settlements"
    __table_args__ = (
        UniqueConstraint("loan_id", name="uq_loan_settlement_loan"),
        CheckConstraint("days_late >= 0", name="ck_settlement_days_late"),
        CheckConstraint(
            "calculated_late_fee >= 0 AND waived_fee >= 0 AND charged_late_fee >= 0",
            name="ck_settlement_fees_non_negative",
        ),
        CheckConstraint(
            "waived_fee + charged_late_fee = calculated_late_fee",
            name="ck_settlement_fees_add_up",
        ),
        CheckConstraint(
            "settlement_mode IN ('ON_TIME', 'CHARGED', 'WAIVED_FULL', 'WAIVED_PARTIAL')",
            name="ck_settlement_mode",
        ),
    )

    # 100% PRIVATE like the vault: user_id only.
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    loan_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("liabilities_vault.id", ondelete="CASCADE"), nullable=False
    )
    direction: Mapped[str] = mapped_column(String(10), nullable=False)
    counterparty_name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    due_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    paid_date: Mapped[date] = mapped_column(Date, nullable=False)
    days_late: Mapped[int] = mapped_column(Integer, nullable=False)
    principal_settled: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    calculated_late_fee: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    waived_fee: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    charged_late_fee: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    total_collected: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    settlement_mode: Mapped[str] = mapped_column(String(20), nullable=False)
    note: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
