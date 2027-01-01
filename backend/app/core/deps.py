import uuid
from typing import Optional, Tuple
from fastapi import Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
import jwt

from app.core.config import settings
from app.core.database import get_db
from app.core.security import decode_access_token
from app.core.errors import (
    AuthenticationFailedException,
    ResourceNotFoundException,
    ForbiddenException,
)
from app.models.user import User
from app.models.family import FamilyMember, FamilyRole

bearer_scheme = HTTPBearer(auto_error=False)


async def get_current_user(
    auth: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    """Authenticates user via short-lived JWT."""
    if not auth or not auth.credentials:
        raise AuthenticationFailedException("Authentication required")

    try:
        payload = decode_access_token(auth.credentials)
        user_id_str: str = payload.get("sub")
        if not user_id_str or payload.get("type") != "access":
            raise AuthenticationFailedException("Invalid token payload")
        user_id = uuid.UUID(user_id_str)
    except (jwt.PyJWTError, ValueError):
        raise AuthenticationFailedException("Invalid or expired token")

    query = select(User).where(User.id == user_id, User.is_active == True)
    result = await db.execute(query)
    user = result.scalar_one_or_none()

    if not user:
        raise AuthenticationFailedException("User not found or inactive")

    # Tokens issued before a password change or "log out everywhere" are rejected.
    if payload.get("ver", 0) != (user.token_version or 0):
        raise AuthenticationFailedException("Session has ended, please sign in again")

    return user


class FamilyAccessChecker:
    def __init__(self, require_admin: bool = False):
        self.require_admin = require_admin

    async def __call__(
        self,
        id: uuid.UUID,  # matches family group id path param {id}
        current_user: User = Depends(get_current_user),
        db: AsyncSession = Depends(get_db),
    ) -> Tuple[User, FamilyMember]:
        query = select(FamilyMember).where(
            FamilyMember.family_group_id == id, FamilyMember.user_id == current_user.id
        )
        result = await db.execute(query)
        membership = result.scalar_one_or_none()

        # If user is not in group, return 404 to avoid leaking existence
        if not membership:
            raise ResourceNotFoundException("FamilyGroup", "Group not found")

        # If admin is required and user is only member, return 403
        if self.require_admin and membership.role != FamilyRole.ADMIN.value:
            raise ForbiddenException("Admin privileges required for this group action")

        return current_user, membership


require_family_member = FamilyAccessChecker(require_admin=False)
require_family_admin = FamilyAccessChecker(require_admin=True)


def is_locked_demo_account(user: User) -> bool:
    """The shared demo login is used by many visitors at once. In demo mode
    nobody may change its password, sign everyone out of it, or rename it."""
    return settings.APP_ENV == "demo" and user.email.lower() in {
        e.lower() for e in settings.DEMO_LOCKED_EMAILS
    }


def is_family_only(user: User) -> bool:
    """The demo's shared family login has no private space of its own."""
    return user.email.lower() in {e.lower() for e in settings.DEMO_FAMILY_ONLY_EMAILS}


async def require_private_space(
    current_user: User = Depends(get_current_user),
) -> None:
    if is_family_only(current_user):
        raise ForbiddenException("This account only has family bills.")
