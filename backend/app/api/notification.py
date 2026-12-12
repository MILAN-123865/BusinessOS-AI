from fastapi import APIRouter, Depends, HTTPException, status
from uuid import UUID
from typing import List, Optional, Dict, Any
from pydantic import BaseModel
from sqlalchemy.future import select
from sqlalchemy import desc, update, delete
from sqlalchemy.ext.asyncio import AsyncSession

from datetime import datetime, timezone
from app.dependencies.database import get_db_session
from app.models.notification import Notification, NotificationPreference
from app.models.user import User
from app.dependencies.auth import get_current_active_user

router = APIRouter(tags=["Notifications"])


@router.get("/notifications")
async def list_notifications(
    page: int = 1,
    limit: int = 50,
    is_read: Optional[bool] = None,
    db: AsyncSession = Depends(get_db_session),
    current_user: User = Depends(get_current_active_user)
):
    query = select(Notification).where(Notification.user_id == current_user.id)
    if is_read is not None:
        query = query.where(Notification.read == is_read)
    query = query.order_by(desc(Notification.created_at)).offset((page - 1) * limit).limit(limit)
    result = await db.execute(query)
    notifications = result.scalars().all()

    # Total and unread counts
    unread_q = select(Notification).where(Notification.user_id == current_user.id, Notification.read == False)
    unread_res = await db.execute(unread_q)
    unread_count = len(unread_res.scalars().all())

    return {
        "success": True,
        "data": {
            "notifications": [
                {
                    "id": str(n.id),
                    "user_id": str(n.user_id),
                    "type": n.type,
                    "title": n.title,
                    "message": n.description or "",
                    "priority": "Normal",
                    "is_read": n.read,
                    "link_url": None,
                    "metadata": {},
                    "created_at": n.created_at.isoformat() if n.created_at else None
                }
                for n in notifications
            ],
            "total": len(notifications),
            "unread_count": unread_count,
            "page": page,
            "limit": limit
        }
    }


@router.post("/notifications/{notification_id}/read")
async def mark_notification_read(
    notification_id: UUID,
    db: AsyncSession = Depends(get_db_session),
    current_user: User = Depends(get_current_active_user)
):
    result = await db.execute(select(Notification).where(Notification.id == notification_id, Notification.user_id == current_user.id))
    notif = result.scalar_one_or_none()
    if not notif:
        raise HTTPException(status_code=404, detail="Notification not found.")
    notif.read = True
    await db.commit()
    await db.refresh(notif)
    return {
        "success": True,
        "data": {
            "id": str(notif.id),
            "user_id": str(notif.user_id),
            "type": notif.type,
            "title": notif.title,
            "message": notif.description or "",
            "priority": "Normal",
            "is_read": notif.read,
            "created_at": notif.created_at.isoformat() if notif.created_at else None
        }
    }


@router.post("/notifications/read-all")
async def mark_all_read(
    db: AsyncSession = Depends(get_db_session),
    current_user: User = Depends(get_current_active_user)
):
    await db.execute(
        update(Notification)
        .where(Notification.user_id == current_user.id)
        .values(read=True)
    )
    await db.commit()
    return {"success": True, "message": "All notifications marked as read."}


@router.delete("/notifications/{notification_id}")
async def delete_notification(
    notification_id: UUID,
    db: AsyncSession = Depends(get_db_session),
    current_user: User = Depends(get_current_active_user)
):
    result = await db.execute(select(Notification).where(Notification.id == notification_id, Notification.user_id == current_user.id))
    notif = result.scalar_one_or_none()
    if not notif:
        raise HTTPException(status_code=404, detail="Notification not found.")
    await db.delete(notif)
    await db.commit()
    return {"success": True, "message": "Notification deleted."}


async def _get_or_create_prefs(db: AsyncSession, user_id: UUID) -> NotificationPreference:
    res = await db.execute(select(NotificationPreference).where(NotificationPreference.user_id == user_id))
    pref = res.scalar_one_or_none()
    if pref:
        return pref
    pref = NotificationPreference(user_id=user_id)
    db.add(pref)
    await db.commit()
    await db.refresh(pref)
    return pref


def _serialize_prefs(pref: NotificationPreference) -> dict:
    return {
        "email_notifications": bool(pref.email_notifications),
        "push_notifications": bool(pref.push_notifications),
        "sms_notifications": bool(pref.sms_notifications),
        "in_app_notifications": bool(pref.in_app_notifications),
        "muted_types": pref.muted_types or [],
        "digest_frequency": pref.digest_frequency or "Immediate",
    }


@router.get("/notification-preferences")
async def get_notification_preferences(
    db: AsyncSession = Depends(get_db_session),
    current_user: User = Depends(get_current_active_user)
):
    pref = await _get_or_create_prefs(db, current_user.id)
    return {"success": True, "data": _serialize_prefs(pref)}


@router.patch("/notification-preferences")
async def update_notification_preferences(
    payload: Dict[str, Any],
    db: AsyncSession = Depends(get_db_session),
    current_user: User = Depends(get_current_active_user)
):
    pref = await _get_or_create_prefs(db, current_user.id)
    for field in ("email_notifications", "push_notifications", "sms_notifications", "in_app_notifications"):
        if field in payload:
            setattr(pref, field, bool(payload[field]))
    if "muted_types" in payload and isinstance(payload["muted_types"], list):
        pref.muted_types = list(payload["muted_types"])
    if "digest_frequency" in payload and isinstance(payload["digest_frequency"], str):
        pref.digest_frequency = payload["digest_frequency"]
    pref.updated_at = datetime.now(timezone.utc)
    db.add(pref)
    await db.commit()
    await db.refresh(pref)
    return {"success": True, "data": _serialize_prefs(pref)}
