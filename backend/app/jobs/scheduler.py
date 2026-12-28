from apscheduler.schedulers.asyncio import AsyncIOScheduler
from app.core.database import AsyncSessionLocal
from app.jobs.reconciliation import reconcile_stale_pending_payments
from app.jobs.outbox_publisher import publish_pending_outbox_events
from app.jobs.overdue_bills import process_overdue_bills

scheduler = AsyncIOScheduler()


async def scheduled_payment_reconciliation_job():
    async with AsyncSessionLocal() as session:
        await reconcile_stale_pending_payments(session)


async def scheduled_outbox_publisher_job():
    async with AsyncSessionLocal() as session:
        await publish_pending_outbox_events(session)


async def scheduled_overdue_bills_job():
    async with AsyncSessionLocal() as session:
        await process_overdue_bills(session)


def start_scheduler():
    scheduler.add_job(
        scheduled_payment_reconciliation_job,
        "interval",
        minutes=5,
        id="payment_reconciliation",
        replace_existing=True,
    )
    scheduler.add_job(
        scheduled_outbox_publisher_job,
        "interval",
        seconds=15,
        id="outbox_publisher",
        replace_existing=True,
    )
    scheduler.add_job(
        scheduled_overdue_bills_job,
        "interval",
        minutes=15,
        id="overdue_bills",
        replace_existing=True,
    )
    scheduler.start()


def shutdown_scheduler():
    if scheduler.running:
        scheduler.shutdown(wait=False)
