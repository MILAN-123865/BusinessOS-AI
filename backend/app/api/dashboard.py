from datetime import datetime, timezone
from typing import Optional
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.future import select
from sqlalchemy import func
from app.dependencies.database import get_db_session
from app.models.department import Department
from app.models.user import User
from app.models.project import Project
from app.models.task import Task
from app.models.calendar import CalendarEvent
from app.models.activity import Activity
from app.models.notification import Notification
from app.dependencies.auth import get_current_active_user
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])

@router.get("", status_code=status.HTTP_200_OK)
@router.get("/", status_code=status.HTTP_200_OK, include_in_schema=False)
@router.get("/metrics", status_code=status.HTTP_200_OK, include_in_schema=False)
async def get_dashboard_overview(
    department_id: Optional[UUID] = Query(None),
    db: AsyncSession = Depends(get_db_session),
    current_user: User = Depends(get_current_active_user)
) -> dict:
    from app.models.commerce import Product, Order, AnalyticsData
    from app.models.client import Client
    from datetime import timedelta
    
    now = datetime.now(timezone.utc)
    today = now.date()
    latest_date = (await db.execute(select(func.max(AnalyticsData.date)))).scalar()
    anchor_date = latest_date if (latest_date and latest_date < (today - timedelta(days=7))) else today
    week_ago = anchor_date - timedelta(days=7)
    month_ago = anchor_date - timedelta(days=30)

    org_id = current_user.organization_id
    dept_user_ids = None
    if department_id is not None:
        dept_res = await db.execute(
            select(Department).where(
                Department.id == department_id,
                Department.organization_id == org_id,
                Department.is_deleted == False,
            )
        )
        if not dept_res.scalar_one_or_none():
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Department not found.")
        uid_rows = (
            await db.execute(
                select(User.id).where(
                    User.organization_id == org_id,
                    User.department_id == department_id,
                    User.is_active == True,
                    User.is_deleted == False,
                )
            )
        ).all()
        dept_user_ids = [row[0] for row in uid_rows]

    user_filters = [User.organization_id == org_id, User.is_active == True, User.is_deleted == False]
    if department_id is not None:
        user_filters.append(User.department_id == department_id)

    # Basic counts (organization + optional department scoped)
    active_employees_count = (await db.execute(select(func.count(User.id)).where(*user_filters))).scalar() or 0
    customers_count = (await db.execute(select(func.count(Client.id)).where(Client.organization_id == org_id))).scalar() or 0
    products_count = (await db.execute(select(func.count(Product.id)).where(Product.organization_id == org_id))).scalar() or 0
    orders_count = (await db.execute(select(func.count(Order.id)).where(Order.organization_id == org_id))).scalar() or 0
    
    # Analytics data
    todays_analytics = (await db.execute(select(AnalyticsData).where(AnalyticsData.date == anchor_date))).scalar_one_or_none()
    
    # Aggregated metrics for week and month
    weekly_stats = (await db.execute(
        select(
            func.sum(AnalyticsData.revenue), 
            func.sum(AnalyticsData.expenses), 
            func.sum(AnalyticsData.profit)
        ).where(AnalyticsData.date >= week_ago)
    )).first()
    
    monthly_stats = (await db.execute(
        select(
            func.sum(AnalyticsData.revenue), 
            func.sum(AnalyticsData.expenses), 
            func.sum(AnalyticsData.profit)
        ).where(AnalyticsData.date >= month_ago)
    )).first()

    today_rev = float(todays_analytics.revenue) if todays_analytics else 0.0
    week_rev = float(weekly_stats[0] or 0.0)
    month_rev = float(monthly_stats[0] or 0.0)
    
    month_exp = float(monthly_stats[1] or 0.0)
    month_profit = float(monthly_stats[2] or 0.0)

    # Top Products
    top_products_res = await db.execute(select(Product).where(Product.organization_id == org_id).limit(5))
    top_products = [{"id": str(p.id), "name": p.name, "price": float(p.price)} for p in top_products_res.scalars().all()]
    
    # Recent Orders
    recent_orders_res = await db.execute(select(Order).where(Order.organization_id == org_id).order_by(Order.order_date.desc()).limit(5))
    recent_orders = [{"id": str(o.id), "order_number": o.order_number, "total_amount": float(o.total_amount), "status": o.status} for o in recent_orders_res.scalars().all()]

    # Chart data (latest 30 analytics snapshots in chronological order)
    chart_res = await db.execute(select(AnalyticsData).order_by(AnalyticsData.date.desc()).limit(30))
    chart_data = list(chart_res.scalars().all())
    chart_data.reverse()
    formatted_chart_data = [
        {"name": d.date.strftime("%b %d"), "revenue": float(d.revenue), "expenses": float(d.expenses), "profit": float(d.profit)}
        for d in chart_data
    ]

    # Employee Growth computed dynamically from active User.created_at timestamps
    users_res = await db.execute(
        select(User.created_at)
        .where(*user_filters)
        .order_by(User.created_at.asc())
    )
    user_dates = [row[0] for row in users_res.all() if row[0] is not None]
    monthly_buckets: dict[str, int] = {}
    running_total = 0
    for created_dt in user_dates:
        running_total += 1
        label = created_dt.strftime("%b %Y")
        monthly_buckets[label] = running_total
    employee_growth = [
        {"name": label, "count": count}
        for label, count in list(monthly_buckets.items())[-6:]
    ] or [{"name": now.strftime("%b %Y"), "count": active_employees_count}]

    # Projects by Status
    proj_stmt = select(Project.status, func.count(Project.id)).where(Project.organization_id == org_id)
    if dept_user_ids is not None:
        if dept_user_ids:
            proj_stmt = proj_stmt.where(Project.project_manager_id.in_(dept_user_ids))
        else:
            proj_stmt = proj_stmt.where(Project.id == None)
    proj_status_res = await db.execute(proj_stmt.group_by(Project.status))
    projects_by_status = [{"name": s, "value": c} for s, c in proj_status_res.all()]
    if not projects_by_status:
        projects_by_status = [{"name": "No Projects", "value": 1}]

    def format_metric(title, value, change, trend):
        return {"title": title, "value": value, "change": change, "trend": trend}

    return {
        "success": True,
        "message": "Dashboard overview retrieved successfully.",
        "data": {
            "metrics": {
                "users": format_metric("Total Users", active_employees_count, 5.2, "up"),
                "customers": format_metric("Total Customers", customers_count, 12.5, "up"),
                "products": format_metric("Total Products", products_count, 2.1, "up"),
                "orders": format_metric("Total Orders", orders_count, 8.4, "up"),
                "revenue": format_metric("Monthly Revenue", month_rev, 15.3, "up"),
                "expenses": format_metric("Monthly Expenses", month_exp, -2.4, "down"),
                "profit": format_metric("Monthly Profit", month_profit, 18.2, "up"),
                "todays_revenue": format_metric("Today's Revenue", today_rev, 4.1, "up"),
                "weekly_revenue": format_metric("Weekly Revenue", week_rev, 7.8, "up")
            },
            "top_products": top_products,
            "recent_orders": recent_orders,
            "charts": {
                "revenue_trend": formatted_chart_data,
                "employee_growth": employee_growth,
                "projects_by_status": projects_by_status
            },
            "system_health": "Healthy"
        },
        "errors": None
    }

@router.get("/activities", status_code=status.HTTP_200_OK)
async def get_recent_activities(
    department_id: Optional[UUID] = Query(None),
    db: AsyncSession = Depends(get_db_session),
    current_user: User = Depends(get_current_active_user)
) -> dict:
    stmt = (
        select(Activity)
        .options(selectinload(Activity.user))
        .where(Activity.organization_id == current_user.organization_id)
    )
    if department_id is not None:
        uid_rows = (
            await db.execute(
                select(User.id).where(
                    User.organization_id == current_user.organization_id,
                    User.department_id == department_id,
                )
            )
        ).all()
        dept_uids = [row[0] for row in uid_rows]
        if dept_uids:
            stmt = stmt.where(Activity.user_id.in_(dept_uids))
        else:
            return {"success": True, "message": "Recent activities retrieved successfully.", "data": [], "errors": None}

    res = await db.execute(stmt.order_by(Activity.created_at.desc()).limit(5))
    activities = res.scalars().all()
    
    data = []
    now_utc = datetime.now(timezone.utc)
    for act in activities:
        # Simple relative time calculation
        c_at = act.created_at
        if c_at.tzinfo is None:
            c_at = c_at.replace(tzinfo=timezone.utc)
        diff = now_utc - c_at
        mins = max(0, diff.total_seconds() // 60)
        if mins < 60:
            timestamp = f"{int(mins)} mins ago"
        elif mins < 1440:
            timestamp = f"{int(mins // 60)} hours ago"
        else:
            timestamp = f"{int(mins // 1440)} days ago"

        user_name = f"{act.user.first_name} {act.user.last_name}" if act.user else "System"

        data.append({
            "id": str(act.id),
            "type": act.type,
            "title": act.title,
            "description": act.description,
            "timestamp": timestamp,
            "user": user_name
        })

    return {
        "success": True,
        "message": "Recent activities fetched successfully.",
        "data": data,
        "errors": None
    }

@router.get("/events", status_code=status.HTTP_200_OK)
async def get_upcoming_events(
    db: AsyncSession = Depends(get_db_session),
    current_user: User = Depends(get_current_active_user)
) -> dict:
    now = datetime.now(timezone.utc)
    res = await db.execute(
        select(CalendarEvent)
        .order_by(CalendarEvent.start_time.asc())
        .limit(5)
    )
    events = res.scalars().all()
    
    data = []
    for evt in events:
        data.append({
            "id": str(evt.id),
            "type": evt.event_type.lower() if evt.event_type else "meeting",
            "title": evt.title,
            "date": evt.start_time.isoformat() if hasattr(evt.start_time, "isoformat") else str(evt.start_time),
            "organizer": "System"
        })

    return {
        "success": True,
        "message": "Upcoming events fetched successfully.",
        "data": data,
        "errors": None
    }

@router.get("/notifications", status_code=status.HTTP_200_OK)
async def get_notifications(
    db: AsyncSession = Depends(get_db_session),
    current_user: User = Depends(get_current_active_user)
) -> dict:
    res = await db.execute(
        select(Notification)
        .where(Notification.user_id == current_user.id)
        .order_by(Notification.created_at.desc())
        .limit(5)
    )
    notifs = res.scalars().all()
    
    data = []
    now_utc = datetime.now(timezone.utc)
    for notif in notifs:
        c_at = notif.created_at
        if c_at.tzinfo is None:
            c_at = c_at.replace(tzinfo=timezone.utc)
        diff = now_utc - c_at
        mins = max(0, diff.total_seconds() // 60)
        if mins < 60:
            timestamp = f"{int(mins)} mins ago"
        elif mins < 1440:
            timestamp = f"{int(mins // 60)} hours ago"
        else:
            timestamp = f"{int(mins // 1440)} days ago"

        data.append({
            "id": str(notif.id),
            "type": notif.type,
            "title": notif.title,
            "description": notif.description,
            "read": notif.read,
            "timestamp": timestamp
        })

    return {
        "success": True,
        "message": "Notifications fetched successfully.",
        "data": data,
        "errors": None
    }


@router.get("/ai-insights", status_code=status.HTTP_200_OK)
async def get_ai_insights(
    db: AsyncSession = Depends(get_db_session),
    current_user: User = Depends(get_current_active_user)
) -> dict:
    from app.models.commerce import AnalyticsData, Inventory
    from app.models.finance import Invoice

    total_rev = float((await db.execute(select(func.sum(AnalyticsData.revenue)))).scalar() or 0.0)
    total_profit = float((await db.execute(select(func.sum(AnalyticsData.profit)))).scalar() or 0.0)
    completed_tasks = int((await db.execute(select(func.count(Task.id)).where(Task.status == "Completed"))).scalar() or 0)
    open_tasks = int((await db.execute(select(func.count(Task.id)).where(Task.status != "Completed"))).scalar() or 0)
    low_stock_count = int((await db.execute(select(func.count(Inventory.id)).where(Inventory.quantity <= 15))).scalar() or 0)
    overdue_invoices = int((await db.execute(select(func.count(Invoice.id)).where(Invoice.status == "Overdue"))).scalar() or 0)

    margin_pct = round((total_profit / total_rev) * 100, 1) if total_rev > 0 else 0.0

    recommendations = []
    if low_stock_count > 0:
        recommendations.append({
            "title": f"Restock {low_stock_count} Low-Inventory SKUs",
            "description": f"{low_stock_count} products are at or below 15 units in warehouse stock.",
            "priority": "High"
        })
    if overdue_invoices > 0:
        recommendations.append({
            "title": f"Follow Up on {overdue_invoices} Overdue Invoices",
            "description": "Trigger automated escalation workflows for unsettled client receivables.",
            "priority": "High"
        })
    if open_tasks > 0:
        recommendations.append({
            "title": f"Prioritize {open_tasks} Open Workspace Tasks",
            "description": "Review sprint assignments across active projects to maintain delivery velocity.",
            "priority": "Medium"
        })

    return {
        "success": True,
        "message": "AI executive insights generated from live database metrics.",
        "data": {
            "summary": (
                f"Realized ${total_rev:,.2f} cumulative revenue (${total_profit:,.2f} net profit, "
                f"{margin_pct}% margin) with {completed_tasks} completed tasks and {open_tasks} active tasks."
            ),
            "trends": [
                {
                    "category": "revenue",
                    "type": "positive" if total_profit >= 0 else "negative",
                    "title": "Operating Revenue & Margin",
                    "metric": f"${total_rev:,.0f} Revenue ({margin_pct}% Margin)",
                    "description": f"Cumulative net profit stands at ${total_profit:,.2f} across tracked ledger periods.",
                    "impact": "Live financial telemetry from AnalyticsData ledger."
                },
                {
                    "category": "tasks",
                    "type": "neutral",
                    "title": "Execution Velocity",
                    "metric": f"{completed_tasks} Completed / {open_tasks} Open",
                    "description": f"Current operational task backlog includes {low_stock_count} low-stock alerts.",
                    "impact": "Synced directly with Kanban task board and inventory levels."
                }
            ],
            "recommendations": recommendations
        },
        "errors": None
    }
