from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import get_current_user, is_family_only, is_locked_demo_account
from app.core.errors import ForbiddenException
from app.models.user import User
from app.repositories.user import UserRepository
from app.schemas.user import UserResponse, UserUpdateRequest

router = APIRouter(prefix="/me", tags=["User Profile"])


@router.get("", response_model=UserResponse)
async def get_me(current_user: User = Depends(get_current_user)):
    profile = UserResponse.model_validate(current_user)
    profile.has_private_space = not is_family_only(current_user)
    profile.is_demo_account = is_locked_demo_account(current_user)
    return profile


@router.patch("", response_model=UserResponse)
async def update_me(
    data: UserUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if is_locked_demo_account(current_user):
        raise ForbiddenException("The shared demo account's profile cannot be changed.")
    repo = UserRepository(db)
    updated = await repo.update_profile(
        user_id=current_user.id,
        display_name=data.display_name,
        timezone=data.timezone,
    )
    profile = UserResponse.model_validate(updated)
    profile.has_private_space = not is_family_only(updated)
    profile.is_demo_account = is_locked_demo_account(updated)
    return profile

