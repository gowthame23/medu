"""
Overdue bill scanner.

Runs on the scheduler. For every bill that is not paid and not deleted:

- UNPAID and the due date has passed (in the owner's local timezone):
  set bill_status to OVERDUE and send one BILL_OVERDUE notification to
  each person the bill belongs to (the user for a personal bill, every
  member for a family bill).
- OVERDUE but the due date is today or later (someone moved the due
  date): set it back to UNPAID. No notification.

Idempotent: each notification has dedupe_key "bill_overdue:<bill id>:<due date>",
which is unique per user in the database, so running the job twice never
sends the same alert twice. If the due date changes and passes again, the
key changes and a new alert is sent.
"""

from datetime import datetime, timezone, date
from typing import Dict, List, Optional
import uuid
import logging
import zoneinfo

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.bill import UpcomingRadar
from app.models.family import FamilyGroup, FamilyMember
from app.models.notification import Notification
from app.models.outbox import OutboxEvent
from app.models.user import User

logger = logging.getLogger(__name__)


def resolve_user_timezone(tz_name: Optional[str]) -> zoneinfo.ZoneInfo:
    """IANA timezone for a user or family; Asia/Kolkata if missing or invalid."""
    if not tz_name:
        return zoneinfo.ZoneInfo("Asia/Kolkata")
    try:
        return zoneinfo.ZoneInfo(tz_name)
    except Exception:
        return zoneinfo.ZoneInfo("Asia/Kolkata")

OVERDUE_TITLE = "Bill overdue"


def overdue_dedupe_key(bill_id: uuid.UUID, due_date: date) -> str:
    return f"bill_overdue:{bill_id}:{due_date.isoformat()}"


async def _local_today(
    session: AsyncSession,
    bill: UpcomingRadar,
    now_utc: datetime,
    tz_cache: Dict[str, Optional[str]],
) -> date:
    """Today's date where the bill's owner lives (user or family timezone)."""
    if bill.user_id is not None:
        key = f"user:{bill.user_id}"
        if key not in tz_cache:
            tz_cache[key] = (
                await session.execute(select(User.timezone).where(User.id == bill.user_id))
            ).scalar_one_or_none()
    else:
        key = f"family:{bill.family_group_id}"
        if key not in tz_cache:
            tz_cache[key] = (
                await session.execute(
                    select(FamilyGroup.timezone).where(
                        FamilyGroup.id == bill.family_group_id
                    )
                )
            ).scalar_one_or_none()
    return now_utc.astimezone(resolve_user_timezone(tz_cache[key])).date()


async def _recipients(session: AsyncSession, bill: UpcomingRadar) -> List[uuid.UUID]:
    if bill.user_id is not None:
        return [bill.user_id]
    rows = await session.execute(
        select(FamilyMember.user_id)
        .join(FamilyGroup, FamilyGroup.id == FamilyMember.family_group_id)
        .where(
            FamilyMember.family_group_id == bill.family_group_id,
            FamilyGroup.deleted_at.is_(None),
        )
    )
    return list(rows.scalars().all())


async def process_overdue_bills(
    session: AsyncSession, now_utc: Optional[datetime] = None
) -> int:
    """Returns the number of bills newly marked OVERDUE."""
    if now_utc is None:
        now_utc = datetime.now(timezone.utc)
    elif now_utc.tzinfo is None:
        now_utc = now_utc.replace(tzinfo=timezone.utc)

    bills = (
        (
            await session.execute(
                select(UpcomingRadar).where(
                    UpcomingRadar.deleted_at.is_(None),
                    UpcomingRadar.bill_status.in_(["UNPAID", "OVERDUE"]),
                )
            )
        )
        .scalars()
        .all()
    )

    tz_cache: Dict[str, Optional[str]] = {}
    newly_overdue = 0
    changed = False

    for bill in bills:
        today = await _local_today(session, bill, now_utc, tz_cache)

        # Due date was moved to today or later: no longer overdue.
        if bill.bill_status == "OVERDUE" and bill.due_date >= today:
            bill.bill_status = "UNPAID"
            changed = True
            continue

        if bill.bill_status != "UNPAID" or bill.due_date >= today:
            continue

        dedupe = overdue_dedupe_key(bill.id, bill.due_date)
        message = (
            f"{bill.title} (₹{bill.amount}) was due on "
            f"{bill.due_date.isoformat()} and is still unpaid."
        )
        try:
            # Status change, notifications and outbox event succeed or fail together.
            async with session.begin_nested():
                bill.bill_status = "OVERDUE"
                for user_id in await _recipients(session, bill):
                    already = (
                        await session.execute(
                            select(Notification.id).where(
                                Notification.user_id == user_id,
                                Notification.dedupe_key == dedupe,
                            )
                        )
                    ).scalar_one_or_none()
                    if already is None:
                        session.add(
                            Notification(
                                user_id=user_id,
                                type="BILL_OVERDUE",
                                title=OVERDUE_TITLE,
                                message=message,
                                related_bill_id=bill.id,
                                dedupe_key=dedupe,
                                is_read=False,
                            )
                        )
                outbox_key = f"outbox:{dedupe}"
                outbox_exists = (
                    await session.execute(
                        select(OutboxEvent.id).where(OutboxEvent.dedupe_key == outbox_key)
                    )
                ).scalar_one_or_none()
                if outbox_exists is None:
                    session.add(
                        OutboxEvent(
                            event_type="BILL_OVERDUE",
                            aggregate_type="Bill",
                            aggregate_id=str(bill.id),
                            payload={"due_date": bill.due_date.isoformat()},
                            dedupe_key=outbox_key,
                            # In-app only for now: nothing to publish.
                            status="DELIVERED",
                        )
                    )
                await session.flush()
            newly_overdue += 1
            changed = True
        except IntegrityError:
            # Another worker sent this alert first; it also set the status.
            logger.debug(f"Overdue alert for bill {bill.id} already exists, skipped")

    if changed:
        await session.commit()

    return newly_overdue
