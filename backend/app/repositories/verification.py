import uuid
from datetime import datetime, timezone, timedelta
from typing import Optional
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.verification import VerificationChallenge


class VerificationRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_sends_in_cooldown(
        self, user_id: uuid.UUID, channel: str, cooldown_seconds: int = 60
    ) -> int:
        cutoff = datetime.now(timezone.utc) - timedelta(seconds=cooldown_seconds)
        stmt = (
            select(func.count())
            .select_from(VerificationChallenge)
            .where(
                VerificationChallenge.user_id == user_id,
                VerificationChallenge.channel == channel,
                VerificationChallenge.created_at >= cutoff,
            )
        )
        res = await self.db.execute(stmt)
        return res.scalar() or 0

    async def get_sends_in_window(
        self, user_id: uuid.UUID, channel: str, window_seconds: int = 3600
    ) -> int:
        cutoff = datetime.now(timezone.utc) - timedelta(seconds=window_seconds)
        stmt = (
            select(func.count())
            .select_from(VerificationChallenge)
            .where(
                VerificationChallenge.user_id == user_id,
                VerificationChallenge.channel == channel,
                VerificationChallenge.created_at >= cutoff,
            )
        )
        res = await self.db.execute(stmt)
        return res.scalar() or 0

    async def invalidate_active_challenges(
        self, user_id: uuid.UUID, channel: str
    ) -> None:
        stmt = select(VerificationChallenge).where(
            VerificationChallenge.user_id == user_id,
            VerificationChallenge.channel == channel,
            VerificationChallenge.consumed_at.is_(None),
        )
        res = await self.db.execute(stmt)
        active_challenges = res.scalars().all()
        now = datetime.now(timezone.utc)
        for c in active_challenges:
            c.consumed_at = now

    async def create_challenge(
        self,
        challenge_id: uuid.UUID,
        user_id: uuid.UUID,
        channel: str,
        target_hash: str,
        code_hash: str,
        expires_at: datetime,
        max_attempts: int = 5,
    ) -> VerificationChallenge:
        challenge = VerificationChallenge(
            id=challenge_id,
            user_id=user_id,
            channel=channel,
            target_hash=target_hash,
            code_hash=code_hash,
            expires_at=expires_at,
            attempts=0,
            max_attempts=max_attempts,
        )
        self.db.add(challenge)
        await self.db.flush()
        return challenge

    async def get_latest_challenge_for_update(
        self, user_id: uuid.UUID, channel: str
    ) -> Optional[VerificationChallenge]:
        stmt = (
            select(VerificationChallenge)
            .where(
                VerificationChallenge.user_id == user_id,
                VerificationChallenge.channel == channel,
            )
            .order_by(VerificationChallenge.created_at.desc())
            .limit(1)
            .with_for_update()
        )
        res = await self.db.execute(stmt)
        return res.scalar_one_or_none()
