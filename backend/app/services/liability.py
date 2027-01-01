import uuid
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import Optional, List, Tuple
from sqlalchemy.ext.asyncio import AsyncSession

from sqlalchemy.exc import IntegrityError

from app.core.dates import local_today
from app.core.errors import (
    ConflictException,
    ResourceNotFoundException,
    ValidationException,
)
from app.repositories.liability import LiabilityRepository
from app.repositories.audit import AuditRepository
from app.schemas.liability import (
    LoanResponse,
    LoanUpdateRequest,
    LoanPaymentResponse,
    LoanPrepaymentResponse,
    DailyCostResponse,
    AmortizationScheduleResponse,
    AmortizationInstallment,
    PrepaymentSimulateResponse,
    SettlementPreviewResponse,
    LoanSettlementResponse,
)


def quantize_money(amount: Decimal) -> Decimal:
    """Rounds to 2 decimal places using ROUND_HALF_UP."""
    return amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def calculate_monthly_emi(
    principal: Decimal, annual_rate: Decimal, tenure_months: int
) -> Decimal:
    """
    Computes monthly EMI using pure Decimal.
    Zero-interest loans handled as principal / tenure_months.
    Formula: P * r * (1+r)^n / ((1+r)^n - 1)
    """
    if tenure_months <= 0:
        raise ValueError("Tenure months must be positive.")

    if annual_rate == Decimal("0"):
        return quantize_money(principal / Decimal(tenure_months))

    # r = annual rate / 12 / 100
    monthly_rate = annual_rate / Decimal("1200")
    one_plus_r = Decimal("1") + monthly_rate
    pow_factor = one_plus_r**tenure_months

    numerator = principal * monthly_rate * pow_factor
    denominator = pow_factor - Decimal("1")

    emi = numerator / denominator
    return quantize_money(emi)


def generate_amortization_schedule(
    principal: Decimal,
    annual_rate: Decimal,
    tenure_months: int,
    start_date: date,
    monthly_emi: Decimal,
) -> Tuple[List[AmortizationInstallment], Decimal, Decimal]:
    """
    Generates monthly amortization schedule.
    Keeps full precision internally and rounds each month consistently,
    with final installment adjusting for residual cents to ensure zero balance.
    """
    schedule = []
    balance = principal
    monthly_rate = annual_rate / Decimal("1200")
    total_interest = Decimal("0.00")
    total_principal = Decimal("0.00")

    for month in range(1, tenure_months + 1):
        if balance <= Decimal("0"):
            break

        # Interest for the month
        interest_part = (
            quantize_money(balance * monthly_rate)
            if annual_rate > 0
            else Decimal("0.00")
        )

        # In final month, or if balance is less than principal part, adjust
        if month == tenure_months or balance + interest_part <= monthly_emi:
            principal_part = balance
            actual_emi = principal_part + interest_part
            balance = Decimal("0.00")
        else:
            principal_part = monthly_emi - interest_part
            balance = balance - principal_part

        total_interest += interest_part
        total_principal += principal_part

        # Advance month date
        payment_year = start_date.year + (start_date.month + month - 1) // 12
        payment_month = (start_date.month + month - 1) % 12 + 1
        payment_day = min(start_date.day, 28)
        payment_date = date(payment_year, payment_month, payment_day)

        schedule.append(
            AmortizationInstallment(
                month_number=month,
                payment_date=payment_date,
                emi=quantize_money(
                    actual_emi if month == tenure_months else monthly_emi
                ),
                principal_paid=quantize_money(principal_part),
                interest_paid=quantize_money(interest_part),
                remaining_balance=quantize_money(balance),
            )
        )

    return schedule, quantize_money(total_principal), quantize_money(total_interest)


def months_elapsed(start_date: date, as_of: date) -> int:
    """
    Number of EMIs that fell due on or before `as_of`.
    Matches generate_amortization_schedule: EMI k is due k months after
    start_date, on day min(start_date.day, 28).
    """
    months = (as_of.year - start_date.year) * 12 + (as_of.month - start_date.month)
    if as_of.day < min(start_date.day, 28):
        months -= 1
    return max(0, months)


def months_to_payoff(
    balance: Decimal, annual_rate: Decimal, monthly_emi: Decimal, max_months: int = 1200
) -> Tuple[int, Decimal]:
    """
    Pays `monthly_emi` every month until `balance` is zero.
    Returns (number of months, total interest paid). The last month pays
    only what is left. Raises ValueError if the EMI does not cover the
    interest (the loan would never end).

    EMIs are rounded to the paisa, so a few rupees can be left after the
    last planned EMI. A leftover below 1% of the EMI is added to the last
    EMI instead of counting as an extra month (the amortization schedule
    does the same in its final month).
    """
    monthly_rate = annual_rate / Decimal("1200")
    rounding_leftover = monthly_emi / Decimal("100")
    months = 0
    total_interest = Decimal("0.00")
    while balance > Decimal("0"):
        interest = quantize_money(balance * monthly_rate)
        if monthly_emi <= interest:
            raise ValueError("Monthly EMI does not cover the monthly interest.")
        if months >= max_months:
            raise ValueError("Loan does not end within the month limit.")
        months += 1
        total_interest += interest
        if balance + interest <= monthly_emi + rounding_leftover:
            break
        balance -= monthly_emi - interest
    return months, quantize_money(total_interest)


def remaining_months_keeping_end_date(
    tenure_months: int,
    start_date: date,
    monthly_emi: Decimal,
    annual_rate: Decimal,
    balance: Decimal,
    as_of: date,
) -> int:
    """
    Months left until the loan's current end date, used when the EMI is
    recalculated but the end date must stay the same.

    Two limits, the smaller one wins:
    - the contract: tenure_months minus the EMIs already due by `as_of`;
    - the current plan: how many months the current EMI needs to clear
      `balance` (earlier REDUCE_TENURE prepayments move the end date closer).
    """
    contractual = tenure_months - months_elapsed(start_date, as_of)
    try:
        by_current_emi, _ = months_to_payoff(balance, annual_rate, monthly_emi)
    except ValueError:
        by_current_emi = contractual
    return max(1, min(contractual, by_current_emi))


def days_late(due_date: Optional[date], paid_date: date) -> int:
    """Whole days after the due date. Paying on the due date is on time."""
    if due_date is None:
        return 0
    return max(0, (paid_date - due_date).days)


def calculate_late_fee(late_fee_type: str, late_fee_amount: Decimal, late_days: int) -> Decimal:
    """
    PER_DAY: amount x days late (5 days late at Rs 100/day = Rs 500).
    PER_MONTH: amount x started 30-day periods (1-30 days late = 1 period,
    31-60 days = 2 periods, ...).
    NONE, or not late: 0.
    """
    if late_days <= 0 or late_fee_type == "NONE":
        return Decimal("0.00")
    if late_fee_type == "PER_DAY":
        return quantize_money(late_fee_amount * late_days)
    if late_fee_type == "PER_MONTH":
        periods = -(-late_days // 30)  # ceiling division
        return quantize_money(late_fee_amount * periods)
    raise ValueError(f"Unknown late fee type: {late_fee_type}")


def settlement_mode(calculated_fee: Decimal, waived: Decimal) -> str:
    if calculated_fee == Decimal("0.00"):
        return "ON_TIME"
    if waived == Decimal("0.00"):
        return "CHARGED"
    if waived == calculated_fee:
        return "WAIVED_FULL"
    return "WAIVED_PARTIAL"


def _rs(amount: Decimal) -> str:
    return f"\u20b9{amount:,.2f}"


def settlement_summary(row) -> str:
    """One copyable line, e.g.
    'Amount ₹10,000.00 + Late fee ₹500.00 (5 days late) - Reduced for you ₹500.00 = Paid ₹10,000.00'
    """
    if row.settlement_mode == "ON_TIME":
        if row.days_late > 0:
            return f"Amount {_rs(row.principal_settled)} paid {row.days_late} days late, no late fee = Paid {_rs(row.total_collected)}"
        return f"Amount {_rs(row.principal_settled)} paid on time = Paid {_rs(row.total_collected)}"
    text = (
        f"Amount {_rs(row.principal_settled)} + Late fee {_rs(row.calculated_late_fee)}"
        f" ({row.days_late} days late)"
    )
    if row.waived_fee > Decimal("0.00"):
        text += f" - Reduced for you {_rs(row.waived_fee)}"
    return text + f" = Paid {_rs(row.total_collected)}"


def split_emi(balance: Decimal, annual_rate: Decimal, emi: Decimal) -> Tuple[Decimal, Decimal]:
    """
    One month's EMI split into (principal, interest) on the current balance.
    Interest is one month at the annual rate; the rest of the EMI repays principal.
    The last EMI only repays what is left, so the balance never goes below zero.
    """
    interest = quantize_money(balance * annual_rate / Decimal("1200"))
    principal = min(emi - interest, balance)
    return quantize_money(principal), interest


def loan_to_response(
    loan,
    remaining_principal,
    is_settled: bool = False,
    last_payment_date: Optional[date] = None,
) -> LoanResponse:
    return LoanResponse(
        id=loan.id,
        loan_name=loan.loan_name,
        principal_amount=loan.principal_amount,
        remaining_principal=remaining_principal,
        interest_rate=loan.interest_rate,
        tenure_months=loan.tenure_months,
        start_date=loan.start_date,
        monthly_emi=loan.monthly_emi,
        currency=loan.currency,
        created_at=loan.created_at,
        direction=loan.direction,
        counterparty_name=loan.counterparty_name,
        due_date=loan.due_date,
        late_fee_type=loan.late_fee_type,
        late_fee_amount=loan.late_fee_amount,
        is_settled=is_settled,
        last_payment_date=last_payment_date,
    )


class LiabilityService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.liability_repo = LiabilityRepository(db)
        self.audit_repo = AuditRepository(db)

    async def _user_today(self, user_id: uuid.UUID) -> date:
        return local_today(await self.liability_repo.get_user_timezone(user_id))

    async def create_loan(
        self,
        user_id: uuid.UUID,
        loan_name: str,
        principal_amount: Decimal,
        interest_rate: Decimal,
        tenure_months: Optional[int],
        start_date: Optional[date] = None,
        currency: str = "INR",
        ip_address: Optional[str] = None,
        direction: str = "BORROWED",
        counterparty_name: Optional[str] = None,
        due_date: Optional[date] = None,
        late_fee_type: str = "NONE",
        late_fee_amount: Decimal = Decimal("0.00"),
    ) -> LoanResponse:
        s_date = start_date or await self._user_today(user_id)
        if due_date is not None and due_date < s_date:
            raise ValidationException(
                "due_date cannot be before the loan's start date.",
                code="DUE_DATE_BEFORE_START",
            )
        if tenure_months is None:
            # LENT loan with no tenure given: months from start to due date (at least 1).
            tenure_months = max(1, months_elapsed(s_date, due_date))
        emi = calculate_monthly_emi(principal_amount, interest_rate, tenure_months)

        loan = await self.liability_repo.create_loan(
            user_id=user_id,
            loan_name=loan_name,
            principal_amount=principal_amount,
            interest_rate=interest_rate,
            tenure_months=tenure_months,
            start_date=s_date,
            monthly_emi=emi,
            currency=currency,
            direction=direction,
            counterparty_name=counterparty_name,
            due_date=due_date,
            late_fee_type=late_fee_type,
            late_fee_amount=late_fee_amount,
        )
        await self.audit_repo.log_action(
            action="LOAN_CREATED",
            entity_type="loan",
            entity_id=str(loan.id),
            user_id=user_id,
            metadata_json={},
            ip_address=ip_address,
            commit=True,
        )
        return loan_to_response(loan, loan.principal_amount, is_settled=False)

    async def delete_loan(
        self, user_id: uuid.UUID, loan_id: uuid.UUID, ip_address: Optional[str] = None
    ) -> None:
        loan = await self.liability_repo.get_loan_by_id(user_id, loan_id)
        if not loan:
            raise ResourceNotFoundException("Loan", "Loan not found in private vault")
        await self.liability_repo.delete_loan(user_id, loan_id)
        await self.audit_repo.log_action(
            action="LOAN_DELETED",
            entity_type="loan",
            entity_id=str(loan_id),
            user_id=user_id,
            metadata_json={},
            ip_address=ip_address,
            commit=True,
        )

    async def get_loan(self, user_id: uuid.UUID, loan_id: uuid.UUID) -> LoanResponse:
        loan = await self.liability_repo.get_loan_by_id(user_id, loan_id)
        if not loan:
            raise ResourceNotFoundException("Loan", "Loan not found in private vault")
        rem = await self.liability_repo.get_remaining_principal(user_id, loan_id)
        last = await self.liability_repo.last_payment_dates([loan.id])
        return loan_to_response(
            loan,
            rem,
            is_settled=await self.liability_repo.is_settled(loan.id),
            last_payment_date=last.get(loan.id),
        )

    async def get_loans(
        self, user_id: uuid.UUID, limit: int = 50, offset: int = 0
    ) -> List[LoanResponse]:
        loans = await self.liability_repo.get_loans(user_id, limit=limit, offset=offset)
        ids = [l.id for l in loans]
        settled_ids = await self.liability_repo.settled_loan_ids(ids)
        last_paid = await self.liability_repo.last_payment_dates(ids)
        results = []
        for l in loans:
            rem = await self.liability_repo.get_remaining_principal(user_id, l.id)
            results.append(
                loan_to_response(
                    l,
                    rem,
                    is_settled=l.id in settled_ids,
                    last_payment_date=last_paid.get(l.id),
                )
            )
        return results

    async def record_emi_paid(
        self, user_id: uuid.UUID, loan_id: uuid.UUID, payment_date: date
    ) -> LoanPaymentResponse:
        """Records one month's EMI on a loan you owe, at most once per calendar month."""
        loan = await self.liability_repo.lock_loan(user_id, loan_id)
        if not loan:
            raise ResourceNotFoundException("Loan", "Loan not found in private vault")
        if loan.direction != "BORROWED":
            raise ValidationException(
                "EMIs apply only to money you borrowed.", code="NOT_AN_EMI_LOAN"
            )
        if await self.liability_repo.is_settled(loan.id):
            raise ConflictException("LOAN_ALREADY_SETTLED", "This loan is already closed.")
        if payment_date < loan.start_date:
            raise ValidationException(
                "payment_date cannot be before the loan's start date.",
                code="PAID_DATE_BEFORE_START",
            )
        if payment_date > await self._user_today(user_id):
            raise ValidationException(
                "payment_date cannot be in the future.", code="PAID_DATE_IN_FUTURE"
            )
        if await self.liability_repo.has_payment_in_month(
            loan.id, payment_date.year, payment_date.month
        ):
            raise ConflictException(
                "EMI_ALREADY_RECORDED", "This month's EMI is already recorded."
            )

        balance = await self.liability_repo.get_remaining_principal(user_id, loan_id)
        if balance <= Decimal("0"):
            raise ConflictException("LOAN_PAID_OFF", "Nothing is left to pay on this loan.")
        principal, interest = split_emi(balance, loan.interest_rate, loan.monthly_emi)
        if principal <= Decimal("0"):
            raise ValidationException(
                "The EMI does not cover this month's interest.", code="EMI_TOO_SMALL"
            )
        return await self.record_payment(
            user_id=user_id,
            loan_id=loan_id,
            payment_date=payment_date,
            principal_paid=principal,
            interest_paid=interest,
        )

    async def record_payment(
        self,
        user_id: uuid.UUID,
        loan_id: uuid.UUID,
        payment_date: date,
        principal_paid: Decimal,
        interest_paid: Decimal,
    ) -> LoanPaymentResponse:
        loan = await self.liability_repo.get_loan_by_id(user_id, loan_id)
        if not loan:
            raise ResourceNotFoundException("Loan", "Loan not found in private vault")

        current_rem = await self.liability_repo.get_remaining_principal(
            user_id, loan_id
        )
        if principal_paid > current_rem:
            raise ValidationException(
                f"Principal paid ({principal_paid}) cannot exceed remaining principal balance ({current_rem})",
                code="PAYMENT_EXCEEDS_PRINCIPAL",
            )
        new_rem = max(Decimal("0.00"), current_rem - principal_paid)

        payment = await self.liability_repo.add_payment(
            loan_id=loan.id,
            payment_date=payment_date,
            principal_paid=principal_paid,
            interest_paid=interest_paid,
            remaining_balance=new_rem,
        )
        return LoanPaymentResponse(
            id=payment.id,
            loan_id=payment.loan_id,
            payment_date=payment.payment_date,
            principal_paid=payment.principal_paid,
            interest_paid=payment.interest_paid,
            remaining_balance=payment.remaining_balance,
            created_at=payment.created_at,
        )

    async def record_prepayment(
        self,
        user_id: uuid.UUID,
        loan_id: uuid.UUID,
        prepayment_date: date,
        lump_sum_amount: Decimal,
        effect: str = "REDUCE_TENURE",
    ) -> LoanPrepaymentResponse:
        loan = await self.liability_repo.get_loan_by_id(user_id, loan_id)
        if not loan:
            raise ResourceNotFoundException("Loan", "Loan not found in private vault")

        current_rem = await self.liability_repo.get_remaining_principal(
            user_id, loan_id
        )
        if lump_sum_amount > current_rem:
            raise ValidationException(
                f"Prepayment amount ({lump_sum_amount}) cannot exceed remaining principal balance ({current_rem})",
                code="PREPAYMENT_EXCEEDS_PRINCIPAL",
            )

        # End date as it stands before this prepayment (for REDUCE_EMI).
        months_left = remaining_months_keeping_end_date(
            tenure_months=loan.tenure_months,
            start_date=loan.start_date,
            monthly_emi=loan.monthly_emi,
            annual_rate=loan.interest_rate,
            balance=current_rem,
            as_of=prepayment_date,
        )

        prepayment = await self.liability_repo.add_prepayment(
            loan_id=loan.id,
            prepayment_date=prepayment_date,
            lump_sum_amount=lump_sum_amount,
            effect=effect,
        )

        # REDUCE_EMI: same end date, lower EMI. Spread the new balance over the
        # months that are LEFT, not over the loan's full original tenure.
        if effect == "REDUCE_EMI":
            new_rem = await self.liability_repo.get_remaining_principal(
                user_id, loan_id
            )
            if new_rem > 0:
                new_emi = calculate_monthly_emi(
                    new_rem, loan.interest_rate, months_left
                )
                await self.liability_repo.update_loan(
                    user_id, loan_id, monthly_emi=new_emi
                )

        return LoanPrepaymentResponse(
            id=prepayment.id,
            loan_id=prepayment.loan_id,
            prepayment_date=prepayment.prepayment_date,
            lump_sum_amount=prepayment.lump_sum_amount,
            effect=prepayment.effect,
            created_at=prepayment.created_at,
        )

    async def update_loan(
        self, user_id: uuid.UUID, loan_id: uuid.UUID, data: LoanUpdateRequest
    ) -> LoanResponse:
        loan = await self.liability_repo.get_loan_by_id(user_id, loan_id)
        if not loan:
            raise ResourceNotFoundException("Loan", "Loan not found in private vault")

        rate = (
            data.interest_rate if data.interest_rate is not None else loan.interest_rate
        )
        tenure = (
            data.tenure_months if data.tenure_months is not None else loan.tenure_months
        )
        rem = await self.liability_repo.get_remaining_principal(user_id, loan_id)

        values = {}
        if data.loan_name is not None:
            values["loan_name"] = data.loan_name
        if data.interest_rate is not None:
            values["interest_rate"] = data.interest_rate
        if data.tenure_months is not None:
            values["tenure_months"] = data.tenure_months

        if (data.interest_rate is not None or data.tenure_months is not None) and rem > 0:
            today = await self._user_today(user_id)
            if data.tenure_months is not None:
                # New total tenure: the months left are what is not yet due.
                elapsed = months_elapsed(loan.start_date, today)
                months_left = tenure - elapsed
                if months_left < 1:
                    raise ValidationException(
                        f"tenure_months ({tenure}) must be greater than the {elapsed} EMIs already due",
                        code="TENURE_ALREADY_ELAPSED",
                    )
            else:
                # Rate change only: keep the current end date.
                months_left = remaining_months_keeping_end_date(
                    tenure_months=loan.tenure_months,
                    start_date=loan.start_date,
                    monthly_emi=loan.monthly_emi,
                    annual_rate=loan.interest_rate,
                    balance=rem,
                    as_of=today,
                )
            values["monthly_emi"] = calculate_monthly_emi(rem, rate, months_left)

        updated = await self.liability_repo.update_loan(user_id, loan_id, **values)
        new_rem = await self.liability_repo.get_remaining_principal(user_id, loan_id)
        return loan_to_response(
            updated, new_rem, is_settled=await self.liability_repo.is_settled(updated.id)
        )

    async def get_daily_cost(
        self, user_id: uuid.UUID, loan_id: uuid.UUID
    ) -> DailyCostResponse:
        loan = await self.liability_repo.get_loan_by_id(user_id, loan_id)
        if not loan:
            raise ResourceNotFoundException("Loan", "Loan not found in private vault")

        # Dynamically compute remaining balance taking into account prepayments and repayments
        remaining_balance = await self.liability_repo.get_remaining_principal(
            user_id, loan_id
        )

        # Daily Cost = balance * annual_rate / 365 / 100
        daily_interest = (remaining_balance * loan.interest_rate) / Decimal("36500")

        return DailyCostResponse(
            loan_id=loan.id,
            loan_name=loan.loan_name,
            remaining_principal=remaining_balance,
            annual_rate=loan.interest_rate,
            daily_interest_cost=quantize_money(daily_interest),
            currency=loan.currency,
        )

    async def get_amortization_schedule(
        self, user_id: uuid.UUID, loan_id: uuid.UUID
    ) -> AmortizationScheduleResponse:
        loan = await self.liability_repo.get_loan_by_id(user_id, loan_id)
        if not loan:
            raise ResourceNotFoundException("Loan", "Loan not found in private vault")

        schedule, total_p, total_i = generate_amortization_schedule(
            principal=loan.principal_amount,
            annual_rate=loan.interest_rate,
            tenure_months=loan.tenure_months,
            start_date=loan.start_date,
            monthly_emi=loan.monthly_emi,
        )

        return AmortizationScheduleResponse(
            loan_id=loan.id,
            monthly_emi=loan.monthly_emi,
            total_principal=total_p,
            total_interest=total_i,
            total_payment=quantize_money(total_p + total_i),
            tenure_months=loan.tenure_months,
            schedule=schedule,
        )

    async def simulate_prepayment(
        self,
        user_id: uuid.UUID,
        loan_id: uuid.UUID,
        prepayment_amount: Decimal,
        prepayment_month: int,
        effect: str = "REDUCE_TENURE",
    ) -> PrepaymentSimulateResponse:
        """
        "What if I prepay X?" starting from the loan as it is TODAY:
        the real remaining principal (after recorded payments and
        prepayments) and the current EMI.

        prepayment_month counts from now: 1 = with the next EMI.
        original_* fields describe the rest of the loan without the
        prepayment; new_* fields describe it with the prepayment.
        """
        loan = await self.liability_repo.get_loan_by_id(user_id, loan_id)
        if not loan:
            raise ResourceNotFoundException("Loan", "Loan not found in private vault")

        balance = await self.liability_repo.get_remaining_principal(user_id, loan_id)
        if balance <= Decimal("0"):
            raise ValidationException(
                "This loan is already paid off.", code="LOAN_ALREADY_PAID"
            )

        rate = loan.interest_rate
        monthly_rate = rate / Decimal("1200")
        emi = loan.monthly_emi

        # Baseline: keep paying the current EMI on today's balance.
        try:
            base_months, base_interest = months_to_payoff(balance, rate, emi)
        except ValueError as e:
            raise ValidationException(str(e), code="EMI_DOES_NOT_COVER_INTEREST")

        if prepayment_month > base_months:
            raise ValidationException(
                f"prepayment_month ({prepayment_month}) cannot exceed the {base_months} months left on this loan",
                code="PREPAYMENT_MONTH_EXCEEDS_TENURE",
            )

        # Pay the normal EMI until the prepayment month.
        paid_interest = Decimal("0.00")
        for _ in range(prepayment_month - 1):
            interest = quantize_money(balance * monthly_rate)
            paid_interest += interest
            balance -= emi - interest

        if prepayment_amount > balance:
            raise ValidationException(
                f"prepayment_amount ({prepayment_amount}) cannot exceed the balance at that month ({quantize_money(balance)})",
                code="PREPAYMENT_EXCEEDS_PRINCIPAL",
            )
        balance -= prepayment_amount
        months_before = prepayment_month - 1

        new_emi = emi
        if balance <= Decimal("0"):
            after_months, after_interest = 0, Decimal("0.00")
        elif effect == "REDUCE_EMI":
            # Same end date: spread what is left over the months left.
            months_left = base_months - months_before
            new_emi = calculate_monthly_emi(balance, rate, months_left)
            after_months, after_interest = months_to_payoff(balance, rate, new_emi)
        else:
            # REDUCE_TENURE: same EMI, loan ends sooner.
            after_months, after_interest = months_to_payoff(balance, rate, emi)

        new_months = months_before + after_months
        new_interest = quantize_money(paid_interest + after_interest)

        return PrepaymentSimulateResponse(
            original_tenure_months=base_months,
            original_total_interest=base_interest,
            new_tenure_months=new_months,
            new_total_interest=new_interest,
            months_saved=max(0, base_months - new_months),
            interest_saved=max(Decimal("0.00"), base_interest - new_interest),
            new_monthly_emi=new_emi,
            effect_applied=effect,
        )

    # Mark paid with a late fee choice
    async def _open_loan_and_fee(self, user_id: uuid.UUID, loan_id: uuid.UUID, paid_date: date):
        loan = await self.liability_repo.get_loan_by_id(user_id, loan_id)
        if not loan:
            raise ResourceNotFoundException("Loan", "Loan not found in private vault")
        if await self.liability_repo.is_settled(loan.id):
            raise ConflictException("LOAN_ALREADY_SETTLED", "This loan is already marked paid.")
        if paid_date < loan.start_date:
            raise ValidationException(
                "paid_date cannot be before the loan's start date.",
                code="PAID_DATE_BEFORE_START",
            )
        if paid_date > await self._user_today(user_id):
            raise ValidationException(
                "paid_date cannot be in the future.", code="PAID_DATE_IN_FUTURE"
            )
        late = days_late(loan.due_date, paid_date)
        fee = calculate_late_fee(loan.late_fee_type, loan.late_fee_amount, late)
        principal_due = await self.liability_repo.get_remaining_principal(user_id, loan_id)
        return loan, late, fee, principal_due

    async def preview_settlement(
        self, user_id: uuid.UUID, loan_id: uuid.UUID, paid_date: date
    ) -> SettlementPreviewResponse:
        loan, late, fee, principal_due = await self._open_loan_and_fee(
            user_id, loan_id, paid_date
        )
        return SettlementPreviewResponse(
            loan_id=loan.id,
            due_date=loan.due_date,
            paid_date=paid_date,
            days_late=late,
            principal_due=principal_due,
            late_fee_type=loan.late_fee_type,
            late_fee_amount=loan.late_fee_amount,
            calculated_late_fee=fee,
        )

    async def settle_loan(
        self,
        user_id: uuid.UUID,
        loan_id: uuid.UUID,
        paid_date: date,
        waived_fee: Decimal = Decimal("0.00"),
        note: Optional[str] = None,
        ip_address: Optional[str] = None,
    ) -> LoanSettlementResponse:
        """
        Marks the loan fully paid:
        - the rest of the principal is recorded as a payment, so the loan
          shows Rs 0 pending everywhere;
        - one write-once LoanSettlement row keeps days late and the late fee
          calculated / waived / charged.
        Both are saved in one transaction.
        """
        loan, late, fee, principal_due = await self._open_loan_and_fee(
            user_id, loan_id, paid_date
        )
        if waived_fee > fee:
            raise ValidationException(
                f"waived_fee ({waived_fee}) cannot be more than the late fee ({fee}).",
                code="WAIVED_EXCEEDS_FEE",
            )
        charged = fee - waived_fee
        clean_note = note.strip() if note and note.strip() else None

        try:
            row = await self.liability_repo.settle_loan(
                loan=loan,
                paid_date=paid_date,
                principal_due=principal_due,
                days_late=late,
                calculated_late_fee=fee,
                waived_fee=waived_fee,
                charged_late_fee=charged,
                total_collected=principal_due + charged,
                settlement_mode=settlement_mode(fee, waived_fee),
                note=clean_note,
            )
        except IntegrityError:
            # Two "mark paid" clicks at once: the unique loan_id lets only one win.
            raise ConflictException("LOAN_ALREADY_SETTLED", "This loan is already marked paid.")

        await self.audit_repo.log_action(
            action="LOAN_SETTLED",
            entity_type="loan",
            entity_id=str(loan.id),
            user_id=user_id,
            metadata_json={},  # private vault: no amounts or names in the audit log
            ip_address=ip_address,
            commit=True,
        )
        return self._settlement_response(row, loan.loan_name)

    async def get_settlement(
        self, user_id: uuid.UUID, loan_id: uuid.UUID
    ) -> LoanSettlementResponse:
        loan = await self.liability_repo.get_loan_by_id(user_id, loan_id)
        if not loan:
            raise ResourceNotFoundException("Loan", "Loan not found in private vault")
        row = await self.liability_repo.get_settlement_by_loan_id(loan.id)
        if not row:
            raise ResourceNotFoundException("LoanSettlement", "Loan is not settled yet")
        return self._settlement_response(row, loan.loan_name)

    @staticmethod
    def _settlement_response(row, loan_name: Optional[str]) -> LoanSettlementResponse:
        return LoanSettlementResponse(
            id=row.id,
            loan_id=row.loan_id,
            loan_name=loan_name,
            direction=row.direction,
            counterparty_name=row.counterparty_name,
            due_date=row.due_date,
            paid_date=row.paid_date,
            days_late=row.days_late,
            principal_settled=row.principal_settled,
            calculated_late_fee=row.calculated_late_fee,
            waived_fee=row.waived_fee,
            charged_late_fee=row.charged_late_fee,
            total_collected=row.total_collected,
            settlement_mode=row.settlement_mode,
            note=row.note,
            summary_text=settlement_summary(row),
            created_at=row.created_at,
        )
