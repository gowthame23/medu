import uuid
from datetime import date
from typing import List
from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import get_current_user, require_private_space
from app.core.rate_limit import get_client_ip
from app.models.user import User
from app.services.liability import LiabilityService
from app.schemas.liability import (
    LoanCreateRequest,
    LoanUpdateRequest,
    LoanResponse,
    LoanPaymentCreateRequest,
    EmiPaidRequest,
    LoanPaymentResponse,
    LoanPrepaymentCreateRequest,
    LoanPrepaymentResponse,
    DailyCostResponse,
    AmortizationScheduleResponse,
    PrepaymentSimulateRequest,
    PrepaymentSimulateResponse,
    SettlementPreviewResponse,
    LoanSettleRequest,
    LoanSettlementResponse,
)

router = APIRouter(
    prefix="/loans", tags=["Liabilities Vault (100% Private)"],
    dependencies=[Depends(require_private_space)],
)


@router.get("", response_model=List[LoanResponse])
async def list_loans(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    service = LiabilityService(db)
    return await service.get_loans(current_user.id, limit=limit, offset=offset)


@router.post("", response_model=LoanResponse, status_code=status.HTTP_201_CREATED)
async def create_loan(
    data: LoanCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    service = LiabilityService(db)
    ip_addr = get_client_ip(request)
    return await service.create_loan(
        user_id=current_user.id,
        loan_name=data.loan_name,
        principal_amount=data.principal_amount,
        interest_rate=data.interest_rate,
        tenure_months=data.tenure_months,
        start_date=data.start_date,
        ip_address=ip_addr,
        direction=data.direction,
        counterparty_name=data.counterparty_name,
        due_date=data.due_date,
        late_fee_type=data.late_fee_type,
        late_fee_amount=data.late_fee_amount,
    )


@router.get("/{id}", response_model=LoanResponse)
async def get_loan_details(
    id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    service = LiabilityService(db)
    return await service.get_loan(current_user.id, id)


@router.get("/{id}/daily-cost", response_model=DailyCostResponse)
async def get_daily_cost(
    id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    service = LiabilityService(db)
    return await service.get_daily_cost(current_user.id, id)


@router.get("/{id}/amortization", response_model=AmortizationScheduleResponse)
async def get_amortization_schedule(
    id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    service = LiabilityService(db)
    return await service.get_amortization_schedule(current_user.id, id)


@router.post("/{id}/simulate-prepayment", response_model=PrepaymentSimulateResponse)
async def simulate_prepayment(
    id: uuid.UUID,
    data: PrepaymentSimulateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    service = LiabilityService(db)
    return await service.simulate_prepayment(
        user_id=current_user.id,
        loan_id=id,
        prepayment_amount=data.prepayment_amount,
        prepayment_month=data.prepayment_month,
        effect=data.effect,
    )


@router.delete("/{id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_loan(
    id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    service = LiabilityService(db)
    ip_addr = get_client_ip(request)
    await service.delete_loan(current_user.id, id, ip_address=ip_addr)


@router.patch("/{id}", response_model=LoanResponse)
async def update_loan(
    id: uuid.UUID,
    data: LoanUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    service = LiabilityService(db)
    return await service.update_loan(current_user.id, id, data)


@router.post(
    "/{id}/payments",
    response_model=LoanPaymentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def record_loan_payment(
    id: uuid.UUID,
    data: LoanPaymentCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    service = LiabilityService(db)
    return await service.record_payment(
        user_id=current_user.id,
        loan_id=id,
        payment_date=data.payment_date,
        principal_paid=data.principal_paid,
        interest_paid=data.interest_paid,
    )


@router.post(
    "/{id}/emi-paid",
    response_model=LoanPaymentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def record_emi_paid(
    id: uuid.UUID,
    data: EmiPaidRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    service = LiabilityService(db)
    return await service.record_emi_paid(
        user_id=current_user.id, loan_id=id, payment_date=data.payment_date
    )


@router.post(
    "/{id}/prepayments",
    response_model=LoanPrepaymentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def record_loan_prepayment(
    id: uuid.UUID,
    data: LoanPrepaymentCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    service = LiabilityService(db)
    return await service.record_prepayment(
        user_id=current_user.id,
        loan_id=id,
        prepayment_date=data.prepayment_date,
        lump_sum_amount=data.lump_sum_amount,
        effect=data.effect,
    )


@router.get("/{id}/settlement-preview", response_model=SettlementPreviewResponse)
async def preview_loan_settlement(
    id: uuid.UUID,
    paid_date: date = Query(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Days late and the late fee for paying on paid_date, before confirming."""
    service = LiabilityService(db)
    return await service.preview_settlement(current_user.id, id, paid_date)


@router.get("/{id}/settlement", response_model=LoanSettlementResponse)
async def get_loan_settlement(
    id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Saved settlement details for a paid-back loan (owner only, 404 otherwise)."""
    service = LiabilityService(db)
    return await service.get_settlement(current_user.id, id)


@router.post(
    "/{id}/settle",
    response_model=LoanSettlementResponse,
    status_code=status.HTTP_201_CREATED,
)
async def settle_loan(
    id: uuid.UUID,
    data: LoanSettleRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Mark paid: charge the late fee (waived_fee=0) or waive all or part of it."""
    service = LiabilityService(db)
    return await service.settle_loan(
        user_id=current_user.id,
        loan_id=id,
        paid_date=data.paid_date,
        waived_fee=data.waived_fee,
        note=data.note,
        ip_address=get_client_ip(request),
    )
