from __future__ import annotations

from typing import List, Optional
from pydantic import BaseModel


class TokenPayload(BaseModel):
    """
    Validated shape of a decoded JWT payload's claims.
    `sub` holds the user's email (the token subject).
    """
    sub: str | None = None
    type: str | None = None
    exp: int | None = None
    iat: int | None = None


class RefreshTokenRequest(BaseModel):
    refresh_token: str


class RegisterRequest(BaseModel):
    email: str
    password: str
    first_name: str
    last_name: str = ""
    organization_name: str


class UserLoginResponse(BaseModel):
    id: str
    email: str
    first_name: str
    last_name: str
    is_superuser: bool
    is_verified: bool
    is_active: bool
    organization_id: Optional[str] = None
    department_id: Optional[str] = None
    roles: List[str] = []
    permissions: List[str] = []


class LoginResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "Bearer"
    user: UserLoginResponse


class ForgotPasswordRequest(BaseModel):
    email: str


class ForgotPasswordResponse(BaseModel):
    success: bool = True
    message: str
    dev_reset_url: Optional[str] = None


class ResetPasswordRequest(BaseModel):
    token: str
    new_password: str


class ResetPasswordResponse(BaseModel):
    success: bool = True
    message: str
