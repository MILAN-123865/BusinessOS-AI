from copy import deepcopy
from datetime import datetime, timezone
import ipaddress
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.dependencies.auth import check_permissions, get_current_active_user
from app.dependencies.database import get_db_session
from app.models.organization import Organization
from app.models.system_setting import SystemSetting
from app.models.user import User
from app.services.cache_service import cache_store

router = APIRouter(tags=["Settings"])


class GeneralSettingsPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    companyName: Optional[str] = Field(default=None, min_length=1, max_length=120)
    supportEmail: Optional[EmailStr] = None
    timezone: Optional[str] = Field(default=None, min_length=1, max_length=64)
    dateFormat: Optional[str] = Field(default=None, min_length=1, max_length=32)
    currency: Optional[str] = Field(default=None, min_length=3, max_length=8)


class SecuritySettingsPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mfaRequired: Optional[bool] = None
    passwordExpiryDays: Optional[int] = Field(default=None, ge=1, le=365)
    sessionTimeoutMinutes: Optional[int] = Field(default=None, ge=5, le=1440)
    allowedIpRanges: Optional[List[str]] = None

    @field_validator("allowedIpRanges")
    @classmethod
    def _validate_ip_ranges(cls, value: Optional[List[str]]) -> Optional[List[str]]:
        if value is None:
            return None
        cleaned: List[str] = []
        for entry in value:
            cidr = entry.strip()
            if not cidr:
                continue
            ipaddress.ip_network(cidr, strict=False)
            cleaned.append(cidr)
        return cleaned


class NotificationsSettingsPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    emailEnabled: Optional[bool] = None
    slackIntegration: Optional[bool] = None
    webhookUrl: Optional[str] = Field(default=None, max_length=500)

    @field_validator("webhookUrl")
    @classmethod
    def _validate_webhook_url(cls, value: Optional[str]) -> Optional[str]:
        if value is None or value == "":
            return value
        if not (value.startswith("https://") or value.startswith("http://")):
            raise ValueError("Webhook URL must start with https:// or http://")
        return value


class FeaturesSettingsPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    aiEnabled: Optional[bool] = None
    workflowsEnabled: Optional[bool] = None
    clientPortalEnabled: Optional[bool] = None


class SystemSettingsPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    general: Optional[GeneralSettingsPatch] = None
    security: Optional[SecuritySettingsPatch] = None
    notifications: Optional[NotificationsSettingsPatch] = None
    features: Optional[FeaturesSettingsPatch] = None

DEFAULT_SETTINGS_TEMPLATE: Dict[str, Any] = {
    "general": {
        "companyName": "Northwind Traders Enterprise",
        "supportEmail": "support@northwind.com",
        "timezone": "UTC",
        "dateFormat": "YYYY-MM-DD",
        "currency": "USD",
    },
    "security": {
        "mfaRequired": False,
        "passwordExpiryDays": 90,
        "sessionTimeoutMinutes": 60,
        "allowedIpRanges": [],
    },
    "notifications": {
        "emailEnabled": True,
        "slackIntegration": False,
        "webhookUrl": "",
    },
    "features": {
        "aiEnabled": True,
        "workflowsEnabled": True,
        "clientPortalEnabled": True,
    },
}


def _serialize_settings(row: SystemSetting) -> Dict[str, Any]:
    return {
        "general": row.general or deepcopy(DEFAULT_SETTINGS_TEMPLATE["general"]),
        "security": row.security or deepcopy(DEFAULT_SETTINGS_TEMPLATE["security"]),
        "notifications": row.notifications or deepcopy(DEFAULT_SETTINGS_TEMPLATE["notifications"]),
        "features": row.features or deepcopy(DEFAULT_SETTINGS_TEMPLATE["features"]),
    }


async def _get_or_create_org_settings(db: AsyncSession, current_user: User) -> SystemSetting:
    res = await db.execute(
        select(SystemSetting).where(SystemSetting.organization_id == current_user.organization_id)
    )
    row = res.scalar_one_or_none()
    if row:
        return row

    org_res = await db.execute(
        select(Organization).where(Organization.id == current_user.organization_id)
    )
    org = org_res.scalar_one_or_none()

    defaults = deepcopy(DEFAULT_SETTINGS_TEMPLATE)
    if org and org.name:
        defaults["general"]["companyName"] = org.name
    if org and org.contact_email:
        defaults["general"]["supportEmail"] = org.contact_email

    row = SystemSetting(
        organization_id=current_user.organization_id,
        general=defaults["general"],
        security=defaults["security"],
        notifications=defaults["notifications"],
        features=defaults["features"],
        updated_by=current_user.id,
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return row


@router.get("/settings")
async def get_system_settings(
    db: AsyncSession = Depends(get_db_session),
    current_user: User = Depends(get_current_active_user),
) -> dict:
    """Retrieve persisted organization settings with tenant-scoped caching."""
    cache_key = f"settings:org:{current_user.organization_id}"
    cached = await cache_store.get_json(cache_key)
    if cached is not None:
        return {"success": True, "data": cached}

    row = await _get_or_create_org_settings(db, current_user)
    serialized = _serialize_settings(row)
    await cache_store.set_json(cache_key, serialized, ttl_seconds=120)
    return {"success": True, "data": serialized}


@router.patch("/settings")
async def update_system_settings(
    payload: SystemSettingsPatch,
    db: AsyncSession = Depends(get_db_session),
    current_user: User = Depends(check_permissions(["organization.manage"])),
) -> dict:
    """Persist validated organization settings updates (requires organization.manage or superuser)."""
    row = await _get_or_create_org_settings(db, current_user)
    patch_dict = payload.model_dump(exclude_unset=True, exclude_none=True)

    for section in ("general", "security", "notifications", "features"):
        if section in patch_dict and isinstance(patch_dict[section], dict):
            current_section = dict(getattr(row, section) or {})
            current_section.update(patch_dict[section])
            setattr(row, section, current_section)

    row.updated_by = current_user.id
    row.updated_at = datetime.now(timezone.utc)
    db.add(row)
    await db.commit()
    await db.refresh(row)

    serialized = _serialize_settings(row)
    await cache_store.set_json(f"settings:org:{current_user.organization_id}", serialized, ttl_seconds=120)
    return {"success": True, "data": serialized}
