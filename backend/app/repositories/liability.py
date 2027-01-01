import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Dict, Optional, List, Set
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.liability import (
    LiabilitiesVault,
    LoanPayment,
    LoanPrepayment,
    LoanSettlement,
)
from app.models.user import User


class LiabilityRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def create_loan(
        self,
        user_id: uuid.UUID,  # MANDATORY owner context
        loan_name: str,
        principal_amount: Decimal,
        interest_rate: Decimal,
        tenure_months: int,
        start_date: date,
        monthly_emi: Decimal,
        currency: str = "INR",
        direction: str = "BORROWED",
        counterparty_name: Optional[str] = None,
        due_date: Optional[date] = None,
        late_fee_type: str = "NONE",
        late_fee_amount: Decimal = Decimal("0.00"),
    ) -> LiabilitiesVault:
        loan = LiabilitiesVault(
            direction=direction,
            counterparty_name=counterparty_name,
            due_date=due_date,
            late_fee_type=late_fee_type,
            late_fee_amount=late_fee_amount,
            user_id=user_id,
            loan_name=loan_name,
            principal_amount=principal_amount,
            interest_rate=interest_rate,
            tenure_months=tenure_months,
            start_date=start_date,
            monthly_emi=monthly_emi,
            currency=currency,
        )
        self.db.add(loan)
        await self.db.commit()
        await self.db.refresh(loan)
        return loan

    async def get_loans(
        self, user_id: uuid.UUID, limit: int = 50, offset: int = 0
    ) -> List[LiabilitiesVault]:
        """Only the acting user's loans."""
        query = (
            select(LiabilitiesVault)
            .where(
                LiabilitiesVault.user_id == user_id,
                LiabilitiesVault.deleted_at.is_(None),
            )
            .order_by(LiabilitiesVault.created_at.desc(), LiabilitiesVault.id.desc())
            .limit(limit)
            .offset(offset)
        )
        result = await self.db.execute(query)
        return list(result.scalars().all())

    async def get_loan_by_id(
        self, user_id: uuid.UUID, loan_id: uuid.UUID
    ) -> Optional[LiabilitiesVault]:
        """Matched on both loan_id and user_id, so it never returns someone else's loan."""
        query = select(LiabilitiesVault).where(
            LiabilitiesVault.id == loan_id,
            LiabilitiesVault.user_id == user_id,
            LiabilitiesVault.deleted_at.is_(None),
        )
        result = await self.db.execute(query)
        return result.scalar_one_or_none()

    async def get_remaining_principal(
        self, user_id: uuid.UUID, loan_id: uuid.UUID
    ) -> Decimal:
        loan = await self.get_loan_by_id(user_id, loan_id)
        if not loan:
            return Decimal("0.00")
        from sqlalchemy import func

        q_prep = select(
            func.coalesce(func.sum(LoanPrepayment.lump_sum_amount), Decimal("0.00"))
        ).where(LoanPrepayment.loan_id == loan_id)
        res_prep = await self.db.execute(q_prep)
        total_prepaid = res_prep.scalar_one()

        q_pay = select(
            func.coalesce(func.sum(LoanPayment.principal_paid), Decimal("0.00"))
        ).where(LoanPayment.loan_id == loan_id)
        res_pay = await self.db.execute(q_pay)
        total_principal_paid = res_pay.scalar_one()

        rem = loan.principal_amount - (total_prepaid + total_principal_paid)
        return max(Decimal("0.00"), rem)

    async def add_payment(
        self,
        loan_id: uuid.UUID,
        payment_date: date,
        principal_paid: Decimal,
        interest_paid: Decimal,
        remaining_balance: Decimal,
    ) -> LoanPayment:
        payment = LoanPayment(
            loan_id=loan_id,
            payment_date=payment_date,
            principal_paid=principal_paid,
            interest_paid=interest_paid,
            remaining_balance=remaining_balance,
        )
        self.db.add(payment)
        await self.db.commit()
        await self.db.refresh(payment)
        return payment

    async def add_prepayment(
        self,
        loan_id: uuid.UUID,
        prepayment_date: date,
        lump_sum_amount: Decimal,
        effect: str = "REDUCE_TENURE",
    ) -> LoanPrepayment:
        prepayment = LoanPrepayment(
            loan_id=loan_id,
            prepayment_date=prepayment_date,
            lump_sum_amount=lump_sum_amount,
            effect=effect,
        )
        self.db.add(prepayment)
        await self.db.commit()
        await self.db.refresh(prepayment)
        return prepayment

    async def update_loan(
        self, user_id: uuid.UUID, loan_id: uuid.UUID, **values
    ) -> Optional[LiabilitiesVault]:
        filtered_values = {k: v for k, v in values.items() if v is not None}
        if filtered_values:
            stmt = (
                update(LiabilitiesVault)
                .where(
                    LiabilitiesVault.id == loan_id,
                    LiabilitiesVault.user_id == user_id,
                    LiabilitiesVault.deleted_at.is_(None),
                )
                .values(**filtered_values)
            )
            await self.db.execute(stmt)
            await self.db.commit()
        return await self.get_loan_by_id(user_id, loan_id)

    async def get_payments(self, loan_id: uuid.UUID) -> List[LoanPayment]:
        query = (
            select(LoanPayment)
            .where(LoanPayment.loan_id == loan_id)
            .order_by(LoanPayment.payment_date.asc())
        )
        res = await self.db.execute(query)
        return res.scalars().all()

    async def get_prepayments(self, loan_id: uuid.UUID) -> List[LoanPrepayment]:
        query = (
            select(LoanPrepayment)
            .where(LoanPrepayment.loan_id == loan_id)
            .order_by(LoanPrepayment.prepayment_date.asc())
        )
        res = await self.db.execute(query)
        return res.scalars().all()

    async def delete_loan(self, user_id: uuid.UUID, loan_id: uuid.UUID) -> bool:
        now = datetime.now(timezone.utc)
        stmt = (
            update(LiabilitiesVault)
            .where(
                LiabilitiesVault.id == loan_id,
                LiabilitiesVault.user_id == user_id,
                LiabilitiesVault.deleted_at.is_(None),
            )
            .values(deleted_at=now)
        )
        result = await self.db.execute(stmt)
        await self.db.commit()
        return result.rowcount > 0

    async def get_user_timezone(self, user_id: uuid.UUID) -> Optional[str]:
        res = await self.db.execute(select(User.timezone).where(User.id == user_id))
        return res.scalar_one_or_none()

    # Settlements
    async def lock_loan(self, user_id: uuid.UUID, loan_id: uuid.UUID) -> Optional[LiabilitiesVault]:
        """Owner's loan with a row lock (PostgreSQL), so two EMI taps run one after the other."""
        res = await self.db.execute(
            select(LiabilitiesVault)
            .where(LiabilitiesVault.id == loan_id, LiabilitiesVault.user_id == user_id)
            .with_for_update()
        )
        return res.scalar_one_or_none()

    async def has_payment_in_month(self, loan_id: uuid.UUID, year: int, month: int) -> bool:
        first = date(year, month, 1)
        nxt = date(year + (month == 12), month % 12 + 1, 1)
        res = await self.db.execute(
            select(LoanPayment.id)
            .where(
                LoanPayment.loan_id == loan_id,
                LoanPayment.payment_date >= first,
                LoanPayment.payment_date < nxt,
            )
            .limit(1)
        )
        return res.scalar_one_or_none() is not None

    async def last_payment_dates(self, loan_ids: List[uuid.UUID]) -> Dict[uuid.UUID, date]:
        if not loan_ids:
            return {}
        res = await self.db.execute(
            select(LoanPayment.loan_id, func.max(LoanPayment.payment_date))
            .where(LoanPayment.loan_id.in_(loan_ids))
            .group_by(LoanPayment.loan_id)
        )
        return {loan_id: last for loan_id, last in res.all()}

    async def is_settled(self, loan_id: uuid.UUID) -> bool:
        res = await self.db.execute(
            select(LoanSettlement.id).where(LoanSettlement.loan_id == loan_id)
        )
        return res.scalar_one_or_none() is not None

    async def get_settlement_by_loan_id(
        self, loan_id: uuid.UUID
    ) -> Optional[LoanSettlement]:
        res = await self.db.execute(
            select(LoanSettlement).where(LoanSettlement.loan_id == loan_id)
        )
        return res.scalar_one_or_none()

    async def settled_loan_ids(self, loan_ids: List[uuid.UUID]) -> Set[uuid.UUID]:
        if not loan_ids:
            return set()
        res = await self.db.execute(
            select(LoanSettlement.loan_id).where(LoanSettlement.loan_id.in_(loan_ids))
        )
        return set(res.scalars().all())

    async def settle_loan(
        self,
        loan: LiabilitiesVault,
        paid_date: date,
        principal_due: Decimal,
        days_late: int,
        calculated_late_fee: Decimal,
        waived_fee: Decimal,
        charged_late_fee: Decimal,
        total_collected: Decimal,
        settlement_mode: str,
        note: Optional[str],
    ) -> LoanSettlement:
        """Final payment + settlement row, committed together (or not at all)."""
        try:
            if principal_due > Decimal("0.00"):
                self.db.add(
                    LoanPayment(
                        loan_id=loan.id,
                        payment_date=paid_date,
                        principal_paid=principal_due,
                        interest_paid=Decimal("0.00"),
                        remaining_balance=Decimal("0.00"),
                    )
                )
            row = LoanSettlement(
                user_id=loan.user_id,
                loan_id=loan.id,
                direction=loan.direction,
                counterparty_name=loan.counterparty_name,
                due_date=loan.due_date,
                paid_date=paid_date,
                days_late=days_late,
                principal_settled=principal_due,
                calculated_late_fee=calculated_late_fee,
                waived_fee=waived_fee,
                charged_late_fee=charged_late_fee,
                total_collected=total_collected,
                settlement_mode=settlement_mode,
                note=note,
            )
            self.db.add(row)
            await self.db.commit()
        except Exception:
            await self.db.rollback()
            raise
        await self.db.refresh(row)
        return row
