import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Optional, List, Literal
from pydantic import Field, field_validator, model_validator

from app.schemas.common import StrictBaseModel, Money


LoanDirection = Literal["BORROWED", "LENT"]
LateFeeType = Literal["NONE", "PER_DAY", "PER_MONTH"]


class LoanCreateRequest(StrictBaseModel):
    loan_name: str = Field(min_length=1, max_length=100)
    principal_amount: Money
    # Required for BORROWED loans. A LENT (friend) loan defaults to 0% and
    # its tenure is worked out from start_date to due_date.
    interest_rate: Optional[Decimal] = Field(None, ge=0, le=50)  # Annual %, 0-50
    tenure_months: Optional[int] = Field(None, gt=0, le=600)  # At most 50 years
    start_date: Optional[date] = None

    direction: LoanDirection = "BORROWED"
    counterparty_name: Optional[str] = Field(None, min_length=1, max_length=100)
    due_date: Optional[date] = None
    late_fee_type: LateFeeType = "NONE"
    late_fee_amount: Money = Decimal("0.00")

    @model_validator(mode="after")
    def check_loan_kind(self):
        if self.counterparty_name is not None:
            self.counterparty_name = self.counterparty_name.strip()
            if not self.counterparty_name:
                raise ValueError("counterparty_name cannot be blank.")
        if self.direction == "BORROWED":
            if self.interest_rate is None or self.tenure_months is None:
                raise ValueError(
                    "interest_rate and tenure_months are required for a BORROWED loan."
                )
        else:
            if not self.counterparty_name:
                raise ValueError("counterparty_name is required for a LENT loan.")
            if self.due_date is None:
                raise ValueError("due_date is required for a LENT loan.")
            if self.interest_rate is None:
                self.interest_rate = Decimal("0")
        if self.late_fee_type == "NONE":
            if self.late_fee_amount != Decimal("0.00"):
                raise ValueError("late_fee_amount must be 0 when late_fee_type is NONE.")
        else:
            if self.due_date is None:
                raise ValueError("A late fee needs a due_date.")
            if self.late_fee_amount <= Decimal("0.00"):
                raise ValueError("late_fee_amount must be greater than zero.")
            if self.late_fee_amount > Decimal("1000000.00"):
                raise ValueError("late_fee_amount cannot exceed 1,000,000.00.")
        if self.start_date and self.due_date and self.due_date < self.start_date:
            raise ValueError("due_date cannot be before start_date.")
        return self

    @field_validator("principal_amount")
    @classmethod
    def validate_principal(cls, v: Decimal) -> Decimal:
        if v <= Decimal("0"):
            raise ValueError("principal_amount must be greater than zero.")
        if v > Decimal("1000000000.00"):
            raise ValueError("principal_amount cannot exceed 1,000,000,000.00.")
        return v

    @field_validator("interest_rate")
    @classmethod
    def validate_rate(cls, v: Optional[Decimal]) -> Optional[Decimal]:
        # null is allowed here (a LENT loan defaults to 0%). Before, null
        # reached Decimal("None") below and crashed with a 500.
        if v is None:
            return None
        if isinstance(v, float):
            raise ValueError("Interest rate must not be float.")
        return Decimal(str(v))


class LoanResponse(StrictBaseModel):
    id: uuid.UUID
    loan_name: str
    principal_amount: Money
    remaining_principal: Optional[Money] = None
    interest_rate: Decimal
    tenure_months: int
    start_date: date
    monthly_emi: Money
    currency: str
    created_at: datetime
    direction: LoanDirection = "BORROWED"
    counterparty_name: Optional[str] = None
    due_date: Optional[date] = None
    late_fee_type: LateFeeType = "NONE"
    late_fee_amount: Money = Decimal("0.00")
    is_settled: bool = False
    last_payment_date: Optional[date] = None  # latest recorded EMI


class LoanUpdateRequest(StrictBaseModel):
    loan_name: Optional[str] = Field(None, min_length=1, max_length=100)
    interest_rate: Optional[Decimal] = Field(None, ge=0, le=50)
    tenure_months: Optional[int] = Field(None, gt=0, le=600)


class LoanPaymentCreateRequest(StrictBaseModel):
    payment_date: date
    principal_paid: Money
    interest_paid: Money

    @field_validator("principal_paid")
    @classmethod
    def validate_principal_paid(cls, v: Decimal) -> Decimal:
        if v <= Decimal("0"):
            raise ValueError("principal_paid must be greater than zero.")
        return v

    @field_validator("interest_paid")
    @classmethod
    def validate_interest_paid(cls, v: Decimal) -> Decimal:
        if v < Decimal("0"):
            raise ValueError("interest_paid cannot be negative.")
        return v


class EmiPaidRequest(StrictBaseModel):
    """'I paid this month's EMI'. The server works out the principal/interest split."""

    payment_date: date


class LoanPaymentResponse(StrictBaseModel):
    id: uuid.UUID
    loan_id: uuid.UUID
    payment_date: date
    principal_paid: Money
    interest_paid: Money
    remaining_balance: Money
    created_at: datetime


class LoanPrepaymentCreateRequest(StrictBaseModel):
    prepayment_date: date
    lump_sum_amount: Money
    effect: str = "REDUCE_TENURE"  # REDUCE_TENURE or REDUCE_EMI

    @field_validator("lump_sum_amount")
    @classmethod
    def validate_lump_sum(cls, v: Decimal) -> Decimal:
        if v <= Decimal("0"):
            raise ValueError("lump_sum_amount must be greater than zero.")
        return v


class LoanPrepaymentResponse(StrictBaseModel):
    id: uuid.UUID
    loan_id: uuid.UUID
    prepayment_date: date
    lump_sum_amount: Money
    effect: str
    created_at: datetime


class DailyCostResponse(StrictBaseModel):
    loan_id: uuid.UUID
    loan_name: str
    remaining_principal: Money
    annual_rate: Decimal
    daily_interest_cost: Money  # balance * rate / 365
    currency: str


class AmortizationInstallment(StrictBaseModel):
    month_number: int
    payment_date: date
    emi: Money
    principal_paid: Money
    interest_paid: Money
    remaining_balance: Money


class AmortizationScheduleResponse(StrictBaseModel):
    loan_id: uuid.UUID
    monthly_emi: Money
    total_principal: Money
    total_interest: Money
    total_payment: Money
    tenure_months: int
    schedule: List[AmortizationInstallment]


class PrepaymentSimulateRequest(StrictBaseModel):
    prepayment_amount: Money
    prepayment_month: int = Field(ge=1)
    effect: str = "REDUCE_TENURE"  # REDUCE_TENURE or REDUCE_EMI

    @field_validator("prepayment_amount")
    @classmethod
    def validate_prepayment(cls, v: Decimal) -> Decimal:
        if v <= Decimal("0"):
            raise ValueError("prepayment_amount must be greater than zero.")
        return v


class PrepaymentSimulateResponse(StrictBaseModel):
    original_tenure_months: int
    original_total_interest: Money
    new_tenure_months: int
    new_total_interest: Money
    months_saved: int
    interest_saved: Money
    new_monthly_emi: Money
    effect_applied: str


# Mark paid (settlement)


class SettlementPreviewResponse(StrictBaseModel):
    """What marking the loan paid on paid_date would mean, before confirming."""

    loan_id: uuid.UUID
    due_date: Optional[date]
    paid_date: date
    days_late: int
    principal_due: Money
    late_fee_type: LateFeeType
    late_fee_amount: Money
    calculated_late_fee: Money


class LoanSettleRequest(StrictBaseModel):
    paid_date: date
    # 0 = charge the full late fee (Option 1). Equal to the fee = waive it all;
    # anything in between = reduced fee (Option 2).
    waived_fee: Money = Decimal("0.00")
    note: Optional[str] = Field(None, max_length=300)

    @field_validator("waived_fee")
    @classmethod
    def validate_waived(cls, v: Decimal) -> Decimal:
        if v < Decimal("0"):
            raise ValueError("waived_fee cannot be negative.")
        return v


class LoanSettlementResponse(StrictBaseModel):
    id: uuid.UUID
    loan_id: uuid.UUID
    loan_name: Optional[str] = None
    direction: LoanDirection
    counterparty_name: Optional[str]
    due_date: Optional[date]
    paid_date: date
    days_late: int
    principal_settled: Money
    calculated_late_fee: Money
    waived_fee: Money
    charged_late_fee: Money
    total_collected: Money
    settlement_mode: Literal["ON_TIME", "CHARGED", "WAIVED_FULL", "WAIVED_PARTIAL"]
    note: Optional[str]
    summary_text: str
    created_at: datetime
