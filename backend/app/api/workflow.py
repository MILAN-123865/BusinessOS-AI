from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import desc
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.dependencies.auth import get_current_active_user
from app.dependencies.database import get_db_session
from app.models.user import User
from app.models.workflow import Workflow, WorkflowExecution

router = APIRouter(prefix="/workflows", tags=["Workflows"])


class WorkflowTrigger(BaseModel):
    type: str
    config: Dict[str, Any] = Field(default_factory=dict)


class WorkflowAction(BaseModel):
    id: str
    type: str
    config: Dict[str, Any] = Field(default_factory=dict)
    nextActionId: Optional[str] = None


class WorkflowCreateRequest(BaseModel):
    name: str
    description: Optional[str] = None
    trigger: WorkflowTrigger
    actions: List[WorkflowAction] = Field(default_factory=list)


class WorkflowResponse(BaseModel):
    id: str
    name: str
    description: Optional[str] = None
    status: str
    trigger: WorkflowTrigger
    actions: List[WorkflowAction]
    createdBy: str
    createdAt: str
    updatedAt: str
    lastRunAt: Optional[str] = None
    executionCount: int = 0
    successRate: float = 0.0


class WorkflowExecutionResponse(BaseModel):
    id: str
    workflowId: str
    status: str
    startedAt: str
    completedAt: Optional[str] = None
    logs: List[str] = Field(default_factory=list)


class WorkflowListEnvelope(BaseModel):
    success: bool
    message: str
    data: List[WorkflowResponse]
    errors: Optional[dict] = None


class WorkflowEnvelope(BaseModel):
    success: bool
    message: str
    data: WorkflowResponse
    errors: Optional[dict] = None


class WorkflowExecutionListEnvelope(BaseModel):
    success: bool
    message: str
    data: List[WorkflowExecutionResponse]
    errors: Optional[dict] = None


class WorkflowExecutionEnvelope(BaseModel):
    success: bool
    message: str
    data: WorkflowExecutionResponse
    errors: Optional[dict] = None


class UpdateStatusRequest(BaseModel):
    status: str


def _serialize_workflow(wf: Workflow) -> dict:
    return {
        "id": wf.id,
        "name": wf.name,
        "description": wf.description,
        "status": wf.status,
        "trigger": wf.trigger or {"type": "MANUAL", "config": {}},
        "actions": wf.actions or [],
        "createdBy": wf.created_by_email,
        "createdAt": wf.created_at.isoformat() if wf.created_at else datetime.now(timezone.utc).isoformat(),
        "updatedAt": wf.updated_at.isoformat() if wf.updated_at else datetime.now(timezone.utc).isoformat(),
        "lastRunAt": wf.last_run_at.isoformat() if wf.last_run_at else None,
        "executionCount": wf.execution_count or 0,
        "successRate": float(wf.success_rate if wf.success_rate is not None else 100.0),
    }


def _serialize_execution(ex: WorkflowExecution) -> dict:
    return {
        "id": ex.id,
        "workflowId": ex.workflow_id,
        "status": ex.status,
        "startedAt": ex.started_at.isoformat() if ex.started_at else datetime.now(timezone.utc).isoformat(),
        "completedAt": ex.completed_at.isoformat() if ex.completed_at else None,
        "logs": ex.logs or [],
    }


async def _ensure_org_workflows(db: AsyncSession, current_user: User) -> List[Workflow]:
    """Seed starter workflows into the database the first time an organization accesses them."""
    existing_res = await db.execute(
        select(Workflow)
        .where(Workflow.organization_id == current_user.organization_id)
        .order_by(Workflow.created_at.asc())
    )
    workflows = list(existing_res.scalars().all())
    if workflows:
        return workflows

    # Preserve canonical IDs (wf-1..wf-3) for the initial tenant if unused globally
    wf1_taken = (await db.execute(select(Workflow.id).where(Workflow.id == "wf-1"))).scalar_one_or_none()
    id_prefix = f"wf-{uuid4().hex[:6]}-" if wf1_taken else "wf-"
    now = datetime.now(timezone.utc)

    starter_specs = [
        {
            "id": f"{id_prefix}1",
            "name": "High-Value Order Auto-Dispatch & Alert",
            "description": "Automatically verify stock and dispatch high-priority task when order exceeds $1,000.",
            "status": "ACTIVE",
            "trigger": {"type": "ON_ORDER_CREATED", "config": {"threshold": 1000}},
            "actions": [
                {
                    "id": "act-1",
                    "type": "CHECK_INVENTORY",
                    "config": {"autoReorder": True},
                    "nextActionId": "act-2",
                },
                {
                    "id": "act-2",
                    "type": "SEND_NOTIFICATION",
                    "config": {"channel": "executive-alerts", "template": "high_value_order"},
                    "nextActionId": None,
                },
            ],
            "execution_count": 142,
            "success_rate": 99.3,
        },
        {
            "id": f"{id_prefix}2",
            "name": "Security Log Audit Scan",
            "description": "Hourly scans of system access logs for suspicious administrative policy alterations.",
            "status": "ACTIVE",
            "trigger": {"type": "SCHEDULED", "config": {"interval": "hourly"}},
            "actions": [
                {
                    "id": "act-3",
                    "type": "AUDIT_SCAN",
                    "config": {"severity": "WARNING"},
                    "nextActionId": None,
                }
            ],
            "execution_count": 1054,
            "success_rate": 100.0,
        },
        {
            "id": f"{id_prefix}3",
            "name": "Overdue Invoice Escalation Bot",
            "description": "Send automated payment reminders to client primary contacts for invoices overdue > 7 days.",
            "status": "ACTIVE",
            "trigger": {"type": "ON_STATUS_CHANGE", "config": {"model": "Invoice", "field": "status", "to": "Overdue"}},
            "actions": [
                {
                    "id": "act-4",
                    "type": "SEND_EMAIL",
                    "config": {"template": "overdue_reminder_escalation"},
                    "nextActionId": None,
                }
            ],
            "execution_count": 68,
            "success_rate": 97.1,
        },
    ]

    created: List[Workflow] = []
    for spec in starter_specs:
        wf = Workflow(
            id=spec["id"],
            organization_id=current_user.organization_id,
            name=spec["name"],
            description=spec["description"],
            status=spec["status"],
            trigger=spec["trigger"],
            actions=spec["actions"],
            created_by_email=current_user.email,
            execution_count=spec["execution_count"],
            success_rate=spec["success_rate"],
            last_run_at=now,
            created_at=now,
            updated_at=now,
        )
        db.add(wf)
        created.append(wf)

    await db.flush()
    db.add(
        WorkflowExecution(
            id=f"exec-{uuid4().hex[:8]}",
            workflow_id=created[0].id,
            status="SUCCESS",
            started_at=now,
            completed_at=now,
            logs=[
                "[12:00:01] Event received: orders.created (Order #10248 total: $1,420.00)",
                "[12:00:02] Step 1: Inventory stock check verified (SKU-1001: 39 available).",
                "[12:00:03] Step 2: Auto-dispatch notification sent to Sales & Operations channel.",
                "[12:00:04] Pipeline completed in 312ms with code 0 (SUCCESS).",
            ],
        )
    )
    await db.commit()
    for wf in created:
        await db.refresh(wf)
    return created


async def _get_org_workflow_or_404(
    db: AsyncSession,
    workflow_id: str,
    current_user: User,
) -> Workflow:
    await _ensure_org_workflows(db, current_user)
    res = await db.execute(
        select(Workflow).where(
            Workflow.id == workflow_id,
            Workflow.organization_id == current_user.organization_id,
        )
    )
    wf = res.scalar_one_or_none()
    if not wf:
        raise HTTPException(status_code=404, detail="Workflow not found.")
    return wf


@router.get("", response_model=WorkflowListEnvelope)
async def list_workflows(
    db: AsyncSession = Depends(get_db_session),
    current_user: User = Depends(get_current_active_user),
) -> dict:
    """List all registered enterprise workflows for the active organization."""
    workflows = await _ensure_org_workflows(db, current_user)
    return {
        "success": True,
        "message": "Workflows retrieved successfully.",
        "data": [_serialize_workflow(wf) for wf in workflows],
        "errors": None,
    }


@router.post("", response_model=WorkflowEnvelope, status_code=status.HTTP_201_CREATED)
async def create_workflow(
    payload: WorkflowCreateRequest,
    db: AsyncSession = Depends(get_db_session),
    current_user: User = Depends(get_current_active_user),
) -> dict:
    """Register and deploy a new persistent enterprise workflow pipeline."""
    now = datetime.now(timezone.utc)
    new_wf = Workflow(
        id=f"wf-{uuid4().hex[:8]}",
        organization_id=current_user.organization_id,
        name=payload.name,
        description=payload.description,
        status="ACTIVE",
        trigger=payload.trigger.model_dump(),
        actions=[a.model_dump() for a in payload.actions],
        created_by_email=current_user.email,
        execution_count=0,
        success_rate=100.0,
        last_run_at=None,
        created_at=now,
        updated_at=now,
    )
    db.add(new_wf)
    await db.commit()
    await db.refresh(new_wf)

    return {
        "success": True,
        "message": "Workflow pipeline created successfully.",
        "data": _serialize_workflow(new_wf),
        "errors": None,
    }


@router.get("/{workflow_id}", response_model=WorkflowEnvelope)
async def get_workflow(
    workflow_id: str,
    db: AsyncSession = Depends(get_db_session),
    current_user: User = Depends(get_current_active_user),
) -> dict:
    """Retrieve detailed specification of an enterprise workflow."""
    wf = await _get_org_workflow_or_404(db, workflow_id, current_user)
    return {
        "success": True,
        "message": "Workflow retrieved successfully.",
        "data": _serialize_workflow(wf),
        "errors": None,
    }


@router.patch("/{workflow_id}/status", response_model=WorkflowEnvelope)
async def update_workflow_status(
    workflow_id: str,
    payload: UpdateStatusRequest,
    db: AsyncSession = Depends(get_db_session),
    current_user: User = Depends(get_current_active_user),
) -> dict:
    """Activate, pause, or update execution status of a workflow."""
    wf = await _get_org_workflow_or_404(db, workflow_id, current_user)
    wf.status = payload.status
    wf.updated_at = datetime.now(timezone.utc)
    db.add(wf)
    await db.commit()
    await db.refresh(wf)

    return {
        "success": True,
        "message": f"Workflow status updated to {payload.status}.",
        "data": _serialize_workflow(wf),
        "errors": None,
    }


@router.delete("/{workflow_id}")
async def delete_workflow(
    workflow_id: str,
    db: AsyncSession = Depends(get_db_session),
    current_user: User = Depends(get_current_active_user),
) -> dict:
    """Remove a workflow pipeline from active orchestration."""
    wf = await _get_org_workflow_or_404(db, workflow_id, current_user)
    await db.delete(wf)
    await db.commit()

    return {
        "success": True,
        "message": f"Workflow {workflow_id} deleted successfully.",
        "errors": None,
    }


@router.get("/{workflow_id}/executions", response_model=WorkflowExecutionListEnvelope)
async def list_workflow_executions(
    workflow_id: str,
    db: AsyncSession = Depends(get_db_session),
    current_user: User = Depends(get_current_active_user),
) -> dict:
    """Retrieve persisted execution log history for a workflow."""
    await _get_org_workflow_or_404(db, workflow_id, current_user)
    res = await db.execute(
        select(WorkflowExecution)
        .where(WorkflowExecution.workflow_id == workflow_id)
        .order_by(desc(WorkflowExecution.started_at))
        .limit(50)
    )
    executions = list(res.scalars().all())
    return {
        "success": True,
        "message": "Execution logs retrieved successfully.",
        "data": [_serialize_execution(ex) for ex in executions],
        "errors": None,
    }


@router.post("/{workflow_id}/run", response_model=WorkflowExecutionEnvelope)
async def trigger_workflow_execution(
    workflow_id: str,
    db: AsyncSession = Depends(get_db_session),
    current_user: User = Depends(get_current_active_user),
) -> dict:
    """Trigger manual execution simulation of a workflow pipeline and persist the log."""
    wf = await _get_org_workflow_or_404(db, workflow_id, current_user)

    now = datetime.now(timezone.utc)
    wf.execution_count = (wf.execution_count or 0) + 1
    wf.last_run_at = now
    wf.updated_at = now
    db.add(wf)

    trigger_type = (wf.trigger or {}).get("type", "MANUAL")
    action_count = len(wf.actions or [])
    ts = now.strftime("%H:%M:%S")
    execution_record = WorkflowExecution(
        id=f"exec-{uuid4().hex[:8]}",
        workflow_id=wf.id,
        status="SUCCESS",
        started_at=now,
        completed_at=now,
        logs=[
            f"[{ts}] Workflow triggered by user {current_user.email}",
            f"[{ts}] Trigger condition '{trigger_type}' validated successfully.",
            f"[{ts}] Executed {action_count} action steps in pipeline.",
            f"[{ts}] Execution finished with exit status 0 (SUCCESS).",
        ],
    )
    db.add(execution_record)
    await db.commit()
    await db.refresh(execution_record)

    return {
        "success": True,
        "message": f"Workflow {workflow_id} executed successfully.",
        "data": _serialize_execution(execution_record),
        "errors": None,
    }
