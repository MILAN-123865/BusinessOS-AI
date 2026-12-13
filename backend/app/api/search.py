import time
from fastapi import APIRouter, Depends, Query
from typing import List, Optional, Dict, Any
from sqlalchemy.future import select
from sqlalchemy import or_
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies.database import get_db_session
from app.models.client import Client
from app.models.project import Project
from app.models.task import Task
from app.models.user import User
from app.models.document import Document
from app.models.knowledge import KnowledgeDocument
from app.dependencies.auth import get_current_active_user

router = APIRouter(tags=["Search"])

_recent_searches: List[Dict[str, Any]] = [
    {"id": "s-1", "user_id": "u-1", "query": "Northwind", "timestamp": "2026-10-28T12:00:00Z"},
    {"id": "s-2", "user_id": "u-1", "query": "Security", "timestamp": "2026-10-28T12:30:00Z"},
]


@router.get("/search")
async def global_search(
    q: str = Query("", description="Search term"),
    types: Optional[str] = Query(None, description="Comma-separated entity types"),
    db: AsyncSession = Depends(get_db_session),
    current_user: User = Depends(get_current_active_user)
):
    started = time.perf_counter()
    if not q or len(q.strip()) < 2:
        return {"success": True, "data": {"results": [], "total": 0, "took_ms": 0}}

    allowed_types = {t.strip().lower() for t in types.split(",") if t.strip()} if types else None
    results = []
    term = f"%{q.strip()}%"
    org_id = current_user.organization_id

    if not allowed_types or "client" in allowed_types:
        c_res = await db.execute(
            select(Client)
            .where(Client.organization_id == org_id, Client.company_name.ilike(term))
            .limit(5)
        )
        for c in c_res.scalars().all():
            results.append({
                "id": f"client-{c.id}",
                "type": "client",
                "title": c.company_name,
                "subtitle": f"Client • {c.country or c.industry or 'Account'}",
                "url": "/clients",
            })

    if not allowed_types or "project" in allowed_types:
        p_res = await db.execute(
            select(Project)
            .where(Project.organization_id == org_id, Project.name.ilike(term))
            .limit(5)
        )
        for p in p_res.scalars().all():
            results.append({
                "id": f"project-{p.id}",
                "type": "project",
                "title": p.name,
                "subtitle": f"Project • {p.status} • {p.priority}",
                "url": "/projects",
            })

    if not allowed_types or "task" in allowed_types:
        t_res = await db.execute(
            select(Task)
            .where(Task.organization_id == org_id, Task.title.ilike(term))
            .limit(5)
        )
        for t in t_res.scalars().all():
            results.append({
                "id": f"task-{t.id}",
                "type": "task",
                "title": t.title,
                "subtitle": f"Task • {t.status} • {t.priority}",
                "url": "/tasks",
            })

    if not allowed_types or "employee" in allowed_types:
        u_res = await db.execute(
            select(User)
            .where(
                User.organization_id == org_id,
                or_(User.first_name.ilike(term), User.last_name.ilike(term), User.email.ilike(term)),
            )
            .limit(5)
        )
        for u in u_res.scalars().all():
            results.append({
                "id": f"employee-{u.id}",
                "type": "employee",
                "title": f"{u.first_name} {u.last_name}".strip(),
                "subtitle": f"Team Member • {u.email}",
                "url": "/employees",
            })

    if not allowed_types or "document" in allowed_types:
        d_res = await db.execute(
            select(Document)
            .where(Document.organization_id == org_id, Document.title.ilike(term))
            .limit(4)
        )
        for d in d_res.scalars().all():
            results.append({
                "id": f"doc-{d.id}",
                "type": "document",
                "title": d.title,
                "subtitle": f"Document • {d.file_type or 'File'}",
                "url": "/documents",
            })

        k_res = await db.execute(
            select(KnowledgeDocument)
            .where(
                KnowledgeDocument.organization_id == org_id,
                or_(KnowledgeDocument.title.ilike(term), KnowledgeDocument.summary.ilike(term)),
            )
            .limit(4)
        )
        for k in k_res.scalars().all():
            results.append({
                "id": f"kb-{k.id}",
                "type": "document",
                "title": k.title,
                "subtitle": f"Knowledge Base • {k.category}",
                "url": "/knowledge-base",
            })

    took_ms = int((time.perf_counter() - started) * 1000)
    return {
        "success": True,
        "data": {
            "results": results,
            "total": len(results),
            "took_ms": took_ms,
        },
    }


@router.get("/search/recent")
async def get_recent_searches(
    current_user: User = Depends(get_current_active_user)
):
    return {"success": True, "data": _recent_searches}


@router.delete("/search/recent")
async def clear_recent_searches(
    current_user: User = Depends(get_current_active_user)
):
    _recent_searches.clear()
    return {"success": True, "message": "Recent searches cleared."}
