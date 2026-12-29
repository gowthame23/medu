from typing import Optional
from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.deps import get_current_user, is_locked_demo_account
from app.core.errors import AuthenticationFailedException, ForbiddenException
from app.core.rate_limit import (
    account_login_limiter,
    login_rate_limiter,
    register_rate_limiter,
    refresh_rate_limiter,
    get_client_ip,
)
from app.models.user import User
from app.services.auth import AuthService
from app.schemas.user import (
    UserRegisterRequest,
    UserLoginRequest,
    RefreshTokenRequest,
    TokenResponse,
    UserResponse,
    ChangePasswordRequest,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


def set_refresh_cookie(response: Response, request: Request, raw_refresh: str):
    is_secure = settings.is_hosted or request.url.scheme == "https"
    response.set_cookie(
        key="mend_refresh_token",
        value=raw_refresh,
        httponly=True,
        secure=is_secure,
        samesite="lax",
        path="/api/v1/auth",
        max_age=settings.REFRESH_TOKEN_EXPIRE_DAYS * 86400,
    )


def no_content_clearing_refresh_cookie(request: Request) -> Response:
    """204 that also removes the refresh cookie.

    Returning a fresh Response discards cookies set on the injected one, so the
    deletion has to go on the response actually sent.
    """
    resp = Response(status_code=status.HTTP_204_NO_CONTENT)
    resp.delete_cookie(
        "mend_refresh_token",
        path="/api/v1/auth",
        httponly=True,
        secure=settings.is_hosted or request.url.scheme == "https",
        samesite="lax",
    )
    return resp


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(register_rate_limiter)],
)
async def register(data: UserRegisterRequest, db: AsyncSession = Depends(get_db)):
    service = AuthService(db)
    return await service.register(
        email=data.email,
        password=data.password,
        display_name=data.display_name,
        timezone_str=data.timezone or "Asia/Kolkata",
    )


@router.post(
    "/login", response_model=TokenResponse, dependencies=[Depends(login_rate_limiter)]
)
async def login(
    data: UserLoginRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
):
    service = AuthService(db)
    user_agent = request.headers.get("user-agent")
    ip_addr = get_client_ip(request)
    # Too many wrong passwords for this account: wait, whatever the address.
    account_login_limiter.check(data.email)
    try:
        token_resp, raw_refresh = await service.login(
            email=data.email,
            password=data.password,
            user_agent=user_agent,
            ip_address=ip_addr,
        )
    except AuthenticationFailedException:
        account_login_limiter.record_failure(data.email)
        raise
    account_login_limiter.reset(data.email)

    # Set httpOnly refresh cookie
    set_refresh_cookie(response, request, raw_refresh)
    return token_resp


@router.post(
    "/refresh",
    response_model=TokenResponse,
    dependencies=[Depends(refresh_rate_limiter)],
)
async def refresh_token(
    request: Request,
    response: Response,
    data: Optional[RefreshTokenRequest] = None,
    db: AsyncSession = Depends(get_db),
):
    cookie_token = request.cookies.get("mend_refresh_token")
    raw_token = (
        data.refresh_token if data and data.refresh_token else None
    ) or cookie_token

    if not raw_token:
        from app.core.errors import AuthenticationFailedException

        raise AuthenticationFailedException("No refresh token provided")

    service = AuthService(db)
    user_agent = request.headers.get("user-agent")
    ip_addr = get_client_ip(request)
    token_resp, new_raw_refresh = await service.refresh_token(
        raw_token, user_agent=user_agent, ip_address=ip_addr
    )

    # Only update cookie if a new token was issued (outside grace window)
    if new_raw_refresh:
        set_refresh_cookie(response, request, new_raw_refresh)
    return token_resp


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    request: Request, response: Response, db: AsyncSession = Depends(get_db)
):
    cookie_token = request.cookies.get("mend_refresh_token")
    service = AuthService(db)
    await service.logout(cookie_token)
    return no_content_clearing_refresh_cookie(request)


@router.post("/logout-all", status_code=status.HTTP_204_NO_CONTENT)
async def logout_all(
    request: Request,
    response: Response,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if is_locked_demo_account(current_user):
        raise ForbiddenException(
            "The shared demo account cannot sign out other visitors."
        )
    service = AuthService(db)
    ip_addr = get_client_ip(request)
    await service.logout_all(current_user.id, ip_address=ip_addr)
    return no_content_clearing_refresh_cookie(request)


@router.post("/change-password", status_code=status.HTTP_204_NO_CONTENT)
async def change_password(
    request: Request,
    data: ChangePasswordRequest,
    response: Response,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if is_locked_demo_account(current_user):
        raise ForbiddenException("The shared demo account's password cannot be changed.")
    service = AuthService(db)
    ip_addr = get_client_ip(request)
    await service.change_password(
        user_id=current_user.id,
        current_password=data.current_password,
        new_password=data.new_password,
        ip_address=ip_addr,
    )
    # All refresh sessions are revoked; clear the cookie too
    return no_content_clearing_refresh_cookie(request)
