"""
Overdue bill scanner (app/jobs/overdue_bills.py).
"""

from datetime import date, datetime, timezone
from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_password
from app.jobs.overdue_bills import process_overdue_bills
from app.models.bill import UpcomingRadar
from app.models.family import FamilyGroup, FamilyMember
from app.models.notification import Notification
from app.models.outbox import OutboxEvent
from app.models.user import User

# 2026-11-20 12:00 UTC = 17:30 the same day in India.
NOW = datetime(2026, 11, 20, 12, 0, tzinfo=timezone.utc)


async def _user(session: AsyncSession, email: str, tz: str = "Asia/Kolkata") -> User:
    user = User(
        email=email,
        password_hash=hash_password("SecurePass123!"),
        display_name=email.split("@")[0],
        timezone=tz,
        is_active=True,
    )
    session.add(user)
    await session.commit()
    await session.refresh(user)
    return user


async def _bill(session: AsyncSession, due: date, **owner) -> UpcomingRadar:
    bill = UpcomingRadar(
        title="Electricity", amount=Decimal("1500.00"), due_date=due, **owner
    )
    session.add(bill)
    await session.commit()
    await session.refresh(bill)
    return bill


async def _alerts(session: AsyncSession, user_id) -> list:
    rows = await session.execute(
        select(Notification).where(
            Notification.user_id == user_id, Notification.type == "BILL_OVERDUE"
        )
    )
    return list(rows.scalars().all())


@pytest.mark.asyncio
async def test_past_due_bill_marked_overdue_once(db_session: AsyncSession):
    user = await _user(db_session, "overdue_once@test.com")
    bill = await _bill(db_session, date(2026, 11, 19), user_id=user.id)

    assert await process_overdue_bills(db_session, now_utc=NOW) == 1
    await db_session.refresh(bill)
    assert bill.bill_status == "OVERDUE"

    alerts = await _alerts(db_session, user.id)
    assert len(alerts) == 1
    assert alerts[0].related_bill_id == bill.id
    assert "2026-11-19" in alerts[0].message

    outbox = await db_session.execute(
        select(OutboxEvent).where(OutboxEvent.aggregate_id == str(bill.id))
    )
    assert len(outbox.scalars().all()) == 1

    # Running again changes nothing and sends nothing.
    assert await process_overdue_bills(db_session, now_utc=NOW) == 0
    assert len(await _alerts(db_session, user.id)) == 1


@pytest.mark.asyncio
async def test_bill_due_today_is_not_overdue(db_session: AsyncSession):
    user = await _user(db_session, "due_today@test.com")
    bill = await _bill(db_session, date(2026, 11, 20), user_id=user.id)

    assert await process_overdue_bills(db_session, now_utc=NOW) == 0
    await db_session.refresh(bill)
    assert bill.bill_status == "UNPAID"
    assert await _alerts(db_session, user.id) == []


@pytest.mark.asyncio
async def test_paid_and_deleted_bills_are_ignored(db_session: AsyncSession):
    user = await _user(db_session, "paid_ignored@test.com")
    paid = await _bill(db_session, date(2026, 11, 1), user_id=user.id)
    paid.bill_status = "PAID"
    deleted = await _bill(db_session, date(2026, 11, 1), user_id=user.id)
    deleted.deleted_at = NOW
    await db_session.commit()

    assert await process_overdue_bills(db_session, now_utc=NOW) == 0
    await db_session.refresh(paid)
    await db_session.refresh(deleted)
    assert paid.bill_status == "PAID"
    assert deleted.bill_status == "UNPAID"
    assert await _alerts(db_session, user.id) == []


@pytest.mark.asyncio
async def test_family_bill_alerts_every_member(db_session: AsyncSession):
    a = await _user(db_session, "family_a@test.com")
    b = await _user(db_session, "family_b@test.com")
    group = FamilyGroup(
        group_name="Home", timezone="Asia/Kolkata", created_by_user_id=a.id
    )
    db_session.add(group)
    await db_session.commit()
    await db_session.refresh(group)
    db_session.add_all(
        [
            FamilyMember(user_id=a.id, family_group_id=group.id, role="ADMIN"),
            FamilyMember(user_id=b.id, family_group_id=group.id),
        ]
    )
    await db_session.commit()
    await _bill(
        db_session,
        date(2026, 11, 18),
        family_group_id=group.id,
        created_by_user_id=a.id,
    )

    assert await process_overdue_bills(db_session, now_utc=NOW) == 1
    assert len(await _alerts(db_session, a.id)) == 1
    assert len(await _alerts(db_session, b.id)) == 1


@pytest.mark.asyncio
async def test_moved_due_date_goes_back_to_unpaid(db_session: AsyncSession):
    user = await _user(db_session, "moved_due@test.com")
    bill = await _bill(db_session, date(2026, 11, 19), user_id=user.id)
    await process_overdue_bills(db_session, now_utc=NOW)
    await db_session.refresh(bill)
    assert bill.bill_status == "OVERDUE"

    bill.due_date = date(2026, 11, 25)
    await db_session.commit()
    assert await process_overdue_bills(db_session, now_utc=NOW) == 0
    await db_session.refresh(bill)
    assert bill.bill_status == "UNPAID"

    # Passes again later: a new alert for the new due date.
    later = datetime(2026, 11, 26, 12, 0, tzinfo=timezone.utc)
    assert await process_overdue_bills(db_session, now_utc=later) == 1
    assert len(await _alerts(db_session, user.id)) == 2


@pytest.mark.asyncio
async def test_uses_owners_local_date(db_session: AsyncSession):
    # 2026-11-20 20:00 UTC is already 2026-11-21 in India, still 2026-11-20 in New York.
    evening = datetime(2026, 11, 20, 20, 0, tzinfo=timezone.utc)
    india = await _user(db_session, "tz_india@test.com", "Asia/Kolkata")
    new_york = await _user(db_session, "tz_ny@test.com", "America/New_York")
    india_bill = await _bill(db_session, date(2026, 11, 20), user_id=india.id)
    ny_bill = await _bill(db_session, date(2026, 11, 20), user_id=new_york.id)

    assert await process_overdue_bills(db_session, now_utc=evening) == 1
    await db_session.refresh(india_bill)
    await db_session.refresh(ny_bill)
    assert india_bill.bill_status == "OVERDUE"
    assert ny_bill.bill_status == "UNPAID"
