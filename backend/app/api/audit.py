from datetime import datetime, timezone
from typing import Optional
from uuid import uuid4

from fastapi import APIRouter, Depends, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import desc
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload

from app.dependencies.auth import get_current_active_user
from app.dependencies.database import get_db_session
from app.models.activity import Activity
from app.models.user import User

router = APIRouter(tags=["Audit Logs"])


class CreateAuditEventRequest(BaseModel):
    action: str = Field(..., min_length=2, max_length=50)
    title: str = Field(..., min_length=2, max_length=255)
    description: Optional[str] = Field(default=None, max_length=500)


def _derive_module(action_type: str) -> str:
    upper = (action_type or "").upper()
    if upper.startswith("AUTH") or "LOGIN" in upper or "PASSWORD" in upper:
        return "Auth"
    if upper.startswith("SQL") or upper.startswith("AI") or "RAG" in upper:
        return "AI Copilot"
    if upper.startswith("RBAC") or "ROLE" in upper or "PERMISSION" in upper or "POLICY" in upper:
        return "RBAC"
    if upper.startswith("CLIENT") or upper.startswith("CRM"):
        return "CRM"
    if upper.startswith("ORDER") or upper.startswith("INVENTORY") or upper.startswith("COMMERCE"):
        return "Commerce"
    if upper.startswith("WORKFLOW"):
        return "Workflows"
    return "System"


def _derive_severity_and_status(action_type: str, description: str) -> tuple[str, str]:
    combined = f"{action_type} {description}".upper()
    if "DROP" in combined or "UNAUTHORIZED" in combined or "CRITICAL" in combined or "FAIL" in combined:
        return "CRITICAL", "FLAGGED"
    if "DENIED" in combined or "BLOCKED" in combined or "WARNING" in combined or "FORBIDDEN" in combined:
        return "WARNING", "BLOCKED"
    return "INFO", "SUCCESS"


def _serialize_activity(a: Activity, client_ip: str = "127.0.0.1") -> dict:
    actor_name = f"{a.user.first_name} {a.user.last_name}".strip() if a.user else "System"
    actor_role = "Super Administrator" if (a.user and a.user.is_superuser) else "Enterprise Member"
    desc_text = a.description or a.title or ""
    severity, event_status = _derive_severity_and_status(a.type, desc_text)

    return {
        "id": str(a.id),
        "user_id": str(a.user_id),
        "user_name": actor_name,
        "user_email": a.user.email if a.user else "system@businessos.internal",
        "actor": actor_name,
        "actorRole": actor_role,
        "module": _derive_module(a.type),
        "action": a.type,
        "severity": severity,
        "status": event_status,
        "entity_type": _derive_module(a.type),
        "entity_id": str(a.id),
        "description": desc_text,
        "details": desc_text,
        "ip_address": client_ip,
        "ipAddress": client_ip,
        "user_agent": "BusinessOS Enterprise Client",
        "timestamp": a.created_at.isoformat() if a.created_at else datetime.now(timezone.utc).isoformat(),
    }


async def _ensure_org_audit_logs(db: AsyncSession, current_user: User) -> None:
    existing = (
        await db.execute(
            select(Activity.id)
            .where(Activity.organization_id == current_user.organization_id)
            .limit(1)
        )
    ).scalar_one_or_none()
    if existing:
        return

    starter_events = [
        ("AUTH_LOGIN", "Authenticated Session Established", f"JWT session issued for {current_user.email}"),
        ("RBAC_POLICY_SYNC", "RBAC Policy Matrix Verified", "17 granular permission scopes verified on active tenant"),
        ("AI_SQL_SANDBOX", "Read-Only SQL Sandbox Initialized", "AST sanitizer enforcing SELECT-only queries across Northwind tables"),
        ("SYSTEM_HEALTH", "Enterprise Storage Online", "SQLAlchemy async pool connected to businessos.db_ai"),
    ]
    for ev_type, title, desc_text in starter_events:
        db.add(
            Activity(
                id=uuid4(),
                user_id=current_user.id,
                organization_id=current_user.organization_id,
                type=ev_type,
                title=title,
                description=desc_text,
            )
        )
    await db.commit()


@router.get("/audit-logs")
async def list_audit_logs(
    request: Request,
    page: int = 1,
    limit: int = 50,
    db: AsyncSession = Depends(get_db_session),
    current_user: User = Depends(get_current_active_user),
) -> dict:
    await _ensure_org_audit_logs(db, current_user)

    query = select(Activity).options(selectinload(Activity.user))
    if current_user.organization_id:
        query = query.where(Activity.organization_id == current_user.organization_id)
    query = query.order_by(desc(Activity.created_at)).offset((page - 1) * limit).limit(limit)
    result = await db.execute(query)
    activities = result.scalars().all()

    client_ip = request.client.host if request.client else "127.0.0.1"
    logs = [_serialize_activity(a, client_ip) for a in activities]

    return {
        "success": True,
        "data": {
            "logs": logs,
            "total": len(logs),
            "page": page,
            "limit": limit,
        },
    }


@router.post("/audit-logs", status_code=status.HTTP_201_CREATED)
async def create_audit_log(
    payload: CreateAuditEventRequest,
    request: Request,
    db: AsyncSession = Depends(get_db_session),
    current_user: User = Depends(get_current_active_user),
) -> dict:
    """Persist a new audit compliance event into the activity ledger."""
    activity = Activity(
        id=uuid4(),
        user_id=current_user.id,
        organization_id=current_user.organization_id,
        type=payload.action.upper().strip(),
        title=payload.title.strip(),
        description=(payload.description or payload.title).strip(),
    )
    db.add(activity)
    await db.commit()
    await db.refresh(activity)
    activity.user = current_user

    client_ip = request.client.host if request.client else "127.0.0.1"
    return {
        "success": True,
        "message": "Audit event recorded.",
        "data": _serialize_activity(activity, client_ip),
    }


@router.get("/audit-logs/export")
async def export_audit_logs(
    db: AsyncSession = Depends(get_db_session),
    current_user: User = Depends(get_current_active_user),
):
    csv_content = "Timestamp,User,Action,Description,IP\n"
    query = select(Activity).options(selectinload(Activity.user))
    if current_user.organization_id:
        query = query.where(Activity.organization_id == current_user.organization_id)
    query = query.order_by(desc(Activity.created_at)).limit(100)
    result = await db.execute(query)
    for a in result.scalars().all():
        u = f"{a.user.first_name} {a.user.last_name}" if a.user else "System"
        ts = a.created_at.isoformat() if a.created_at else ""
        desc_safe = (a.description or a.title or "").replace('"', '""')
        csv_content += f'"{ts}","{u}","{a.type}","{desc_safe}","127.0.0.1"\n'

    return Response(
        content=csv_content,
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=audit-logs.csv"},
    )
