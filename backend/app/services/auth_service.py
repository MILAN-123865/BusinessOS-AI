import logging
import re
import smtplib
import uuid
from datetime import datetime, timezone
from email.message import EmailMessage
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy.future import select

from app.config.settings import settings
from app.core.security import (
    verify_password,
    get_password_hash,
    create_access_token,
    create_refresh_token,
    decode_token,
    decode_refresh_token,
    create_password_reset_token,
    decode_password_reset_token,
    InvalidTokenError,
)
from app.services.cache_service import cache_store
from app.services.user_service import UserService

logger = logging.getLogger(__name__)
from app.models.organization import Organization
from app.models.department import Department
from app.models.user import User
from app.models.role import Role
from app.models.user_role import UserRole


class AuthService:
    """
    Enterprise Authentication Service.
    Responsible for login, registration, and JWT token lifecycle.
    """

    def __init__(self, user_service: UserService):
        self.user_service = user_service

    async def login(self, email: str, password: str, client_ip: str = "unknown"):
        clean_email = email.lower().strip()
        rl_key = f"login:{client_ip}:{clean_email}"
        allowed, retry_after = await cache_store.check_rate_limit(
            rl_key,
            settings.RATE_LIMIT_LOGIN_ATTEMPTS,
            settings.RATE_LIMIT_LOGIN_WINDOW_SECONDS,
            increment=False,
        )
        if not allowed:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many failed login attempts. Please try again later.",
                headers={"Retry-After": str(retry_after)},
            )

        # Load user with roles & permissions
        user = await self.user_service.user_repo.get_with_auth_context(clean_email)

        if user is None:
            await cache_store.check_rate_limit(
                rl_key,
                settings.RATE_LIMIT_LOGIN_ATTEMPTS,
                settings.RATE_LIMIT_LOGIN_WINDOW_SECONDS,
                increment=True,
            )
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password."
            )

        if not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="User account is inactive."
            )

        if not verify_password(password, user.hashed_password):
            await cache_store.check_rate_limit(
                rl_key,
                settings.RATE_LIMIT_LOGIN_ATTEMPTS,
                settings.RATE_LIMIT_LOGIN_WINDOW_SECONDS,
                increment=True,
            )
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password."
            )

        await cache_store.reset_rate_limit(rl_key)

        user.last_login_at = datetime.now(timezone.utc)
        self.user_service.user_repo.db.add(user)
        await self.user_service.user_repo.db.flush()

        access_token = create_access_token(
            subject=user.email
        )

        refresh_token = create_refresh_token(
            subject=user.email
        )

        # Collect roles and permissions
        role_names = []
        permission_names = set()

        if getattr(user, "user_roles", None):
            for ur in user.user_roles:
                if ur.role:
                    role_names.append(ur.role.name)
                    if hasattr(ur.role, "permissions") and ur.role.permissions:
                        for p in ur.role.permissions:
                            permission_names.add(p.name)

        if user.is_superuser:
            if not role_names:
                role_names.append("Super Administrator")
            permission_names.add("permissions.manage")
            permission_names.add("roles.manage")

        return {
            "access_token": access_token,
            "refresh_token": refresh_token,
            "token_type": "Bearer",
            "user": {
                "id": str(user.id),
                "email": user.email,
                "first_name": user.first_name,
                "last_name": user.last_name,
                "is_superuser": user.is_superuser,
                "is_verified": user.is_verified,
                "is_active": user.is_active,
                "organization_id": str(user.organization_id) if user.organization_id else None,
                "department_id": str(user.department_id) if user.department_id else None,
                "roles": role_names,
                "permissions": sorted(list(permission_names)),
            }
        }

    async def register(
        self,
        email: str,
        password: str,
        first_name: str,
        last_name: str,
        organization_name: str,
    ):
        db = self.user_service.user_repo.db
        clean_email = email.lower().strip()

        # Check existing user
        existing_user = await self.user_service.user_repo.get_by_email(clean_email)
        if existing_user is not None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Email address is already registered."
            )

        # 1. Organization creation or lookup
        clean_org_name = organization_name.strip()
        slug = re.sub(r"[^a-z0-9]+", "-", clean_org_name.lower()).strip("-")
        if not slug:
            slug = f"org-{uuid.uuid4().hex[:8]}"

        org_res = await db.execute(select(Organization).where(Organization.slug == slug))
        existing_org = org_res.scalar_one_or_none()
        if existing_org is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An organization with this name already exists. Request an invite from its administrator or choose a different workspace name.",
            )

        org = Organization(
            name=clean_org_name,
            slug=slug,
            description=f"Enterprise tenant for {clean_org_name}",
            is_active=True,
        )
        db.add(org)
        await db.flush()

        # 2. Default Department
        dept_code = f"EXEC-{uuid.uuid4().hex[:6].upper()}"
        dept = Department(
            organization_id=org.id,
            name="Executive Leadership",
            code=dept_code,
            description="Executive and administrative management",
            is_active=True
        )
        db.add(dept)
        await db.flush()

        # 3. User Creation
        new_user = User(
            organization_id=org.id,
            department_id=dept.id,
            email=clean_email,
            hashed_password=get_password_hash(password),
            first_name=first_name.strip(),
            last_name=last_name.strip() if last_name else "",
            is_active=True,
            is_verified=True,
            is_superuser=True,
        )
        db.add(new_user)
        await db.flush()

        # 4. Role Assignment
        role_res = await db.execute(select(Role).where(Role.name == "Super Administrator"))
        admin_role = role_res.scalar_one_or_none()
        if admin_role:
            user_role = UserRole(user_id=new_user.id, role_id=admin_role.id)
            db.add(user_role)
            await db.flush()

        await db.commit()
        await db.refresh(new_user)

        access_token = create_access_token(subject=new_user.email)
        refresh_token = create_refresh_token(subject=new_user.email)

        return {
            "access_token": access_token,
            "refresh_token": refresh_token,
            "token_type": "Bearer",
            "user": {
                "id": str(new_user.id),
                "email": new_user.email,
                "first_name": new_user.first_name,
                "last_name": new_user.last_name,
                "is_superuser": new_user.is_superuser,
                "is_verified": new_user.is_verified,
                "is_active": new_user.is_active,
                "organization_id": str(new_user.organization_id),
                "department_id": str(new_user.department_id),
                "roles": ["Super Administrator"],
                "permissions": ["permissions.manage", "roles.manage"],
            }
        }

    async def refresh_token(self, token: str):
        try:
            payload = decode_refresh_token(token)
            email = payload.get("sub")
            jti = payload.get("jti")
            if email is None or payload.get("type") != "refresh":
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid token payload."
                )
            if await cache_store.is_token_revoked(jti):
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Refresh token has been revoked."
                )
        except InvalidTokenError:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired refresh token."
            )

        user = await self.user_service.user_repo.get_by_email(email)
        if not user or not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User not found or inactive."
            )

        if jti:
            exp = payload.get("exp")
            ttl = int(exp - datetime.now(timezone.utc).timestamp()) if isinstance(exp, (int, float)) else 604800
            await cache_store.revoke_token(jti, ttl_seconds=max(ttl, 60))

        access_token = create_access_token(subject=user.email)
        rotated_refresh = create_refresh_token(subject=user.email)
        return {
            "access_token": access_token,
            "refresh_token": rotated_refresh,
            "token_type": "Bearer"
        }

    async def request_password_reset(self, email: str) -> dict:
        clean_email = email.lower().strip()
        user = await self.user_service.user_repo.get_by_email(clean_email)

        generic_msg = (
            "If an account exists for that email address, password reset instructions have been sent."
        )
        if not user or not user.is_active:
            return {"success": True, "message": generic_msg, "dev_reset_url": None}

        reset_token = create_password_reset_token(subject=user.email)
        frontend_base = str(settings.FRONTEND_URL).rstrip("/")
        reset_url = f"{frontend_base}/reset-password?token={reset_token}"

        if settings.SMTP_USERNAME and settings.SMTP_PASSWORD:
            try:
                msg = EmailMessage()
                msg["Subject"] = f"{settings.APP_NAME} — Password Reset Instructions"
                msg["From"] = f"{settings.EMAIL_FROM_NAME} <{settings.EMAIL_FROM_ADDRESS}>"
                msg["To"] = user.email
                msg.set_content(
                    f"Hello {user.first_name},\n\n"
                    f"Use the following link within {settings.PASSWORD_RESET_TOKEN_EXPIRE_MINUTES} minutes to reset your password:\n"
                    f"{reset_url}\n\n"
                    f"If you did not request this, you can safely ignore this email."
                )
                with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=10) as server:
                    if settings.SMTP_USE_TLS:
                        server.starttls()
                    server.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
                    server.send_message(msg)
            except Exception as exc:
                logger.warning(f"Failed to send password reset email to {user.email}: {exc}")
        else:
            logger.info(f"[Password Reset] Generated reset link for {user.email}: {reset_url}")

        return {
            "success": True,
            "message": generic_msg,
            "dev_reset_url": reset_url if settings.ENVIRONMENT in ("local", "development") else None,
        }

    async def reset_password(self, token: str, new_password: str) -> dict:
        if len(new_password) < 6:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="New password must be at least 6 characters long.",
            )

        try:
            payload = decode_password_reset_token(token)
            email = payload.get("sub")
            reset_jti = payload.get("jti")
            if not email or await cache_store.is_token_revoked(reset_jti):
                raise InvalidTokenError("Missing token subject or already redeemed.")
        except InvalidTokenError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid or expired password reset token.",
            )

        user = await self.user_service.user_repo.get_by_email(email)
        if not user or not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User account not found or inactive.",
            )

        db = self.user_service.user_repo.db
        user.hashed_password = get_password_hash(new_password)
        db.add(user)
        await db.commit()

        if reset_jti:
            await cache_store.revoke_token(reset_jti, ttl_seconds=settings.PASSWORD_RESET_TOKEN_EXPIRE_MINUTES * 60)

        return {
            "success": True,
            "message": "Your password has been reset successfully. You can now sign in.",
        }

    async def logout(self, access_token: Optional[str], refresh_token: Optional[str] = None) -> dict:
        """Revoke active access and optional refresh tokens so they cannot be replayed."""
        now_ts = datetime.now(timezone.utc).timestamp()
        if access_token:
            try:
                payload = decode_token(access_token)
                exp = payload.get("exp")
                ttl = int(exp - now_ts) if isinstance(exp, (int, float)) else 3600
                await cache_store.revoke_token(payload.get("jti", ""), ttl_seconds=max(ttl, 60))
            except InvalidTokenError:
                pass
        if refresh_token:
            try:
                payload = decode_refresh_token(refresh_token)
                exp = payload.get("exp")
                ttl = int(exp - now_ts) if isinstance(exp, (int, float)) else 604800
                await cache_store.revoke_token(payload.get("jti", ""), ttl_seconds=max(ttl, 60))
            except InvalidTokenError:
                pass
        return {"success": True, "message": "Signed out and session tokens revoked."}
