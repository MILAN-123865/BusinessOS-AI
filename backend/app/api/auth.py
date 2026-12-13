from typing import Optional
from fastapi import APIRouter, Body, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel

from app.dependencies.db import get_db
from app.repositories.user_repository import UserRepository
from app.services.user_service import UserService
from app.services.auth_service import AuthService
from app.services.cache_service import cache_store
from app.schemas.auth import (
    ForgotPasswordRequest,
    ForgotPasswordResponse,
    LoginResponse,
    RefreshTokenRequest,
    RegisterRequest,
    ResetPasswordRequest,
    ResetPasswordResponse,
)

router = APIRouter(
    prefix="/auth",
    tags=["Authentication"]
)


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("X-Forwarded-For", "").split(",")[0].strip()
    if forwarded:
        return forwarded
    return request.client.host if request.client else "unknown"


@router.post("/register", response_model=LoginResponse, status_code=status.HTTP_201_CREATED)
async def register(
    payload: RegisterRequest,
    request: Request,
    db=Depends(get_db),
):
    """Self-serve enterprise onboarding: provisions a new organization and admin user."""
    allowed, retry_after = await cache_store.check_rate_limit(
        f"register:{_client_ip(request)}", max_attempts=20, window_seconds=300
    )
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many registration attempts. Please try again later.",
            headers={"Retry-After": str(retry_after)},
        )

    user_repo = UserRepository(db)
    user_service = UserService(user_repo)
    auth_service = AuthService(user_service)

    return await auth_service.register(
        email=payload.email,
        password=payload.password,
        first_name=payload.first_name,
        last_name=payload.last_name,
        organization_name=payload.organization_name,
    )


@router.post("/login", response_model=LoginResponse)
async def login(
    request: Request,
    form_data: OAuth2PasswordRequestForm = Depends(),
    db=Depends(get_db),
):
    """Authenticate user with OAuth2 form credentials and issue access/refresh JWTs."""
    user_repo = UserRepository(db)
    user_service = UserService(user_repo)
    auth_service = AuthService(user_service)

    return await auth_service.login(
        form_data.username,
        form_data.password,
        client_ip=_client_ip(request),
    )


@router.post("/refresh")
async def refresh_token(
    request: RefreshTokenRequest,
    db=Depends(get_db),
):
    """Rotate and refresh an expired or active JWT access token using a refresh token."""
    user_repo = UserRepository(db)
    user_service = UserService(user_repo)
    auth_service = AuthService(user_service)

    return await auth_service.refresh_token(request.refresh_token)


@router.post("/forgot-password", response_model=ForgotPasswordResponse)
async def forgot_password(
    payload: ForgotPasswordRequest,
    request: Request,
    db=Depends(get_db),
):
    """Generate a signed password reset link and dispatch via SMTP if configured."""
    allowed, retry_after = await cache_store.check_rate_limit(
        f"forgot:{_client_ip(request)}", max_attempts=15, window_seconds=300
    )
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many password reset requests. Please try again later.",
            headers={"Retry-After": str(retry_after)},
        )

    user_repo = UserRepository(db)
    user_service = UserService(user_repo)
    auth_service = AuthService(user_service)

    return await auth_service.request_password_reset(payload.email)


@router.post("/reset-password", response_model=ResetPasswordResponse)
async def reset_password(
    request: ResetPasswordRequest,
    db=Depends(get_db),
):
    """Verify a password reset token and update the user's password."""
    user_repo = UserRepository(db)
    user_service = UserService(user_repo)
    auth_service = AuthService(user_service)

    return await auth_service.reset_password(request.token, request.new_password)


class LogoutRequest(BaseModel):
    refresh_token: Optional[str] = None


@router.post("/logout")
async def logout(
    request: Request,
    payload: Optional[LogoutRequest] = Body(default=None),
    db=Depends(get_db),
):
    """Revoke current access and optional refresh tokens so they cannot be reused."""
    auth_header = request.headers.get("Authorization", "")
    access_token = auth_header.split(" ", 1)[1] if auth_header.startswith("Bearer ") else None
    user_repo = UserRepository(db)
    user_service = UserService(user_repo)
    auth_service = AuthService(user_service)
    return await auth_service.logout(
        access_token=access_token,
        refresh_token=payload.refresh_token if payload else None,
    )
