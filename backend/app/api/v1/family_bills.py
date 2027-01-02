import uuid
from typing import List, Tuple, Optional
from fastapi import APIRouter, Body, Depends, File, Header, Query, Request, UploadFile, status
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import require_family_member, require_family_admin, is_family_only
from app.core.errors import ForbiddenException, ValidationException
from app.repositories.family import FamilyRepository
from app.core.rate_limit import get_client_ip
from app.models.user import User
from app.models.family import FamilyMember
from app.services.bill import BillService
from app.services.payment import PaymentService
from app.services.proof import ProofService
from app.schemas.bill import (
    UpcomingRadarCreateRequest,
    UpcomingRadarUpdateRequest,
    UpcomingRadarResponse,
    UpcomingRadarDetailResponse,
    FamilyMarkPaidRequest,
    MockBBPSFetchRequest,
    FetchedBillResponse,
    BillProofMetadataResponse,
)
from app.schemas.payment import (
    PaymentResponse,
    PaymentHistoryItemResponse,
)

router = APIRouter(prefix="/families/{id}", tags=["Family Bills & Payments"])


@router.get("/bills", response_model=List[UpcomingRadarResponse])
async def list_family_bills(
    id: uuid.UUID,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    auth_data: Tuple[User, FamilyMember] = Depends(require_family_member),
    db: AsyncSession = Depends(get_db),
):
    service = BillService(db)
    return await service.get_family_bills(id, limit=limit, offset=offset)


@router.get("/bills/radar", response_model=List[UpcomingRadarResponse])
async def get_family_radar(
    id: uuid.UUID,
    horizon_days: int = Query(7, ge=1, le=365),
    auth_data: Tuple[User, FamilyMember] = Depends(require_family_member),
    db: AsyncSession = Depends(get_db),
):
    service = BillService(db)
    return await service.get_family_radar(id, horizon_days=horizon_days)


@router.post(
    "/bills", response_model=UpcomingRadarResponse, status_code=status.HTTP_201_CREATED
)
async def create_family_bill(
    id: uuid.UUID,
    data: UpcomingRadarCreateRequest,
    auth_data: Tuple[User, FamilyMember] = Depends(require_family_member),
    db: AsyncSession = Depends(get_db),
):
    member_user, _ = auth_data
    service = BillService(db)
    return await service.create_family_bill(
        family_group_id=id,
        created_by_user_id=member_user.id,
        title=data.title,
        amount=data.amount,
        due_date=data.due_date,
        consumer_number=data.consumer_number,
        website_url=data.website_url,
        amount_varies=data.amount_varies,
        category=data.category or "utility",
        recurrence_interval=data.recurrence_interval or "NONE",
    )


@router.get("/bills/{bid}", response_model=UpcomingRadarDetailResponse)
async def get_family_bill_details(
    id: uuid.UUID,
    bid: uuid.UUID,
    auth_data: Tuple[User, FamilyMember] = Depends(require_family_member),
    db: AsyncSession = Depends(get_db),
):
    service = BillService(db)
    return await service.get_family_bill(id, bid)


@router.patch("/bills/{bid}", response_model=UpcomingRadarResponse)
async def update_family_bill(
    id: uuid.UUID,
    bid: uuid.UUID,
    data: UpcomingRadarUpdateRequest,
    auth_data: Tuple[User, FamilyMember] = Depends(require_family_admin),
    db: AsyncSession = Depends(get_db),
):
    service = BillService(db)
    return await service.update_family_bill(
        family_group_id=id,
        bill_id=bid,
        title=data.title,
        amount=data.amount,
        due_date=data.due_date,
        consumer_number=data.consumer_number,
        website_url=data.website_url,
        clear_website_url=(
            "website_url" in data.model_fields_set and data.website_url is None
        ),
        amount_varies=data.amount_varies,
        category=data.category,
        recurrence_interval=data.recurrence_interval,
    )


@router.delete("/bills/{bid}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_family_bill(
    id: uuid.UUID,
    bid: uuid.UUID,
    auth_data: Tuple[User, FamilyMember] = Depends(require_family_admin),
    db: AsyncSession = Depends(get_db),
):
    service = BillService(db)
    await service.delete_family_bill(id, bid)


async def _resolve_payer(
    db: AsyncSession, family_id: uuid.UUID, user: User, paid_by_id: Optional[uuid.UUID]
) -> User:
    """Whose payment this is. The family login is shared, so it must name a
    member; everyone else can only pay in their own name."""
    if not is_family_only(user):
        if paid_by_id not in (None, user.id):
            raise ForbiddenException("You can only record your own payment.")
        return user
    members = await FamilyRepository(db).get_group_members(family_id)
    for _, member in members:
        if member.id == paid_by_id and not is_family_only(member):
            return member
    raise ValidationException(
        "Choose the family member who paid.", code="PAYER_REQUIRED"
    )


@router.post("/bills/{bid}/pay", response_model=PaymentResponse)
async def pay_family_bill(
    id: uuid.UUID,
    bid: uuid.UUID,
    request: Request,
    idempotency_key: Optional[str] = Header(None, alias="Idempotency-Key"),
    data: Optional[FamilyMarkPaidRequest] = None,
    auth_data: Tuple[User, FamilyMember] = Depends(require_family_member),
    db: AsyncSession = Depends(get_db),
):
    payer, _ = auth_data
    paid_by = await _resolve_payer(db, id, payer, data and data.paid_by_user_id)
    if not idempotency_key:
        idempotency_key = f"key_{uuid.uuid4().hex}"

    service = PaymentService(db)
    ip_addr = get_client_ip(request)
    return await service.pay_bill(
        bill_id=bid,
        idempotency_key=idempotency_key,
        payer=payer,
        paid_by=paid_by,
        family_group_id=id,
        ip_address=ip_addr,
    )


@router.post("/bills/{bid}/mark-paid", response_model=UpcomingRadarResponse)
async def mark_family_bill_paid(
    id: uuid.UUID,
    bid: uuid.UUID,
    request: Request,
    data: Optional[FamilyMarkPaidRequest] = Body(default=None),
    auth_data: Tuple[User, FamilyMember] = Depends(require_family_member),
    db: AsyncSession = Depends(get_db),
):
    """Records a payment made outside Mend.

    Individual members record their own payments; the shared family login
    names which member paid.
    """
    user, _ = auth_data
    paid_by = await _resolve_payer(db, id, user, data and data.paid_by_user_id)

    service = BillService(db)
    return await service.mark_family_bill_paid(
        family_group_id=id,
        bill_id=bid,
        user=user,
        paid_by=paid_by,
        amount=data.amount if data else None,
        covers=data.covers.value if data and data.covers else None,
        next_due_date=data.next_due_date if data else None,
        proof_reference=data.proof_reference if data else None,
        paid_on=data.paid_on if data else None,
        paid_time=data.paid_time if data else None,
        ip_address=get_client_ip(request),
    )


@router.post("/bills/{bid}/payment/cancel", response_model=PaymentResponse)
async def cancel_family_bill_payment(
    id: uuid.UUID,
    bid: uuid.UUID,
    request: Request,
    auth_data: Tuple[User, FamilyMember] = Depends(require_family_member),
    db: AsyncSession = Depends(get_db),
):
    payer, _ = auth_data
    service = PaymentService(db)
    ip_addr = get_client_ip(request)
    return await service.cancel_pending_payment(
        bill_id=bid, user=payer, family_group_id=id, ip_address=ip_addr
    )


@router.get("/payments", response_model=List[PaymentHistoryItemResponse])
async def list_family_payments(
    id: uuid.UUID,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    auth_data: Tuple[User, FamilyMember] = Depends(require_family_member),
    db: AsyncSession = Depends(get_db),
):
    service = PaymentService(db)
    rows = await service.payment_repo.get_family_payment_history(
        id, limit=limit, offset=offset
    )
    return [
        PaymentHistoryItemResponse(
            transaction_id=txn.id,
            bill_id=txn.bill_id,
            bill_title=title,
            amount=txn.amount,
            status=txn.status,
            payment_reference=txn.payment_reference,
            proof_reference=txn.proof_reference,
            paid_by_display_name=txn.paid_by_display_name_snapshot,
            verified_timestamp=txn.verified_timestamp,
            created_at=txn.created_at,
        )
        for txn, title in rows
    ]


@router.post("/bills/{bid}/proof", response_model=BillProofMetadataResponse)
async def upload_family_bill_proof(
    id: uuid.UUID,
    bid: uuid.UUID,
    request: Request,
    file: UploadFile = File(...),
    auth_data: Tuple[User, FamilyMember] = Depends(require_family_member),
    db: AsyncSession = Depends(get_db),
):
    member_user, _ = auth_data
    await BillService(db).get_family_bill(id, bid)
    return await ProofService(db).upload_proof(
        bid, member_user, file, ip_address=get_client_ip(request)
    )


@router.get("/bills/{bid}/proof")
async def get_family_bill_proof(
    id: uuid.UUID,
    bid: uuid.UUID,
    auth_data: Tuple[User, FamilyMember] = Depends(require_family_member),
    db: AsyncSession = Depends(get_db),
):
    await BillService(db).get_family_bill(id, bid)
    proof = await ProofService(db).get_proof(bid)
    return Response(
        content=proof.file_bytes,
        media_type=proof.content_type,
        headers={
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, max-age=300",
            "Content-Disposition": "inline",
        },
    )


@router.delete("/bills/{bid}/proof", status_code=status.HTTP_204_NO_CONTENT)
async def delete_family_bill_proof(
    id: uuid.UUID,
    bid: uuid.UUID,
    request: Request,
    auth_data: Tuple[User, FamilyMember] = Depends(require_family_member),
    db: AsyncSession = Depends(get_db),
):
    user, _ = auth_data
    await BillService(db).get_family_bill(id, bid)
    await ProofService(db).delete_proof(
        bid, user, ip_address=get_client_ip(request)
    )


@router.post("/bills/fetch-bbps", response_model=FetchedBillResponse)
async def fetch_bbps_bill(
    id: uuid.UUID,
    data: MockBBPSFetchRequest,
    auth_data: Tuple[User, FamilyMember] = Depends(require_family_admin),
    db: AsyncSession = Depends(get_db),
):
    service = BillService(db)
    return await service.fetch_bbps_mock_bill(data.biller_id, data.consumer_number)
