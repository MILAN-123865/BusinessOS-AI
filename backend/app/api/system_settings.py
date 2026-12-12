from copy import deepcopy
from datetime import datetime, timezone
from typing import Any, Dict

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.dependencies.auth import check_permissions, get_current_active_user
from app.dependencies.database import get_db_session
from app.models.organization import Organization
from app.models.system_setting import SystemSetting
from app.models.user import User

router = APIRouter(tags=["Settings"])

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
    """Retrieve persisted organization settings."""
    row = await _get_or_create_org_settings(db, current_user)
    return {"success": True, "data": _serialize_settings(row)}


@router.patch("/settings")
async def update_system_settings(
    payload: Dict[str, Any],
    db: AsyncSession = Depends(get_db_session),
    current_user: User = Depends(check_permissions(["organization.manage"])),
) -> dict:
    """Persist organization settings updates (requires organization.manage or superuser)."""
    row = await _get_or_create_org_settings(db, current_user)

    for section in ("general", "security", "notifications", "features"):
        if section in payload and isinstance(payload[section], dict):
            current_section = dict(getattr(row, section) or {})
            current_section.update(payload[section])
            setattr(row, section, current_section)

    row.updated_by = current_user.id
    row.updated_at = datetime.now(timezone.utc)
    db.add(row)
    await db.commit()
    await db.refresh(row)

    return {"success": True, "data": _serialize_settings(row)}
