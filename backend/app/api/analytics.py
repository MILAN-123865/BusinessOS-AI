from datetime import datetime, timezone, timedelta
import json
from fastapi import APIRouter, Depends, status, Query, Response
from sqlalchemy.future import select
from sqlalchemy import func
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies.database import get_db_session
from app.dependencies.auth import get_current_active_user
from app.models.user import User

router = APIRouter(prefix="/analytics", tags=["Analytics"])


def _period_start_date(period: str, today):
    if period == "quarter":
        return today - timedelta(days=90)
    if period == "year":
        return today - timedelta(days=365)
    if period == "all_time":
        return None
    return today - timedelta(days=30)


@router.get("", status_code=status.HTTP_200_OK)
async def get_analytics_data(
    period: str = Query("month", description="month, quarter, year, all_time"),
    db: AsyncSession = Depends(get_db_session),
    current_user: User = Depends(get_current_active_user)
) -> dict:
    from app.models.commerce import AnalyticsData

    now = datetime.now(timezone.utc)
    today = now.date()

    # Anchor relative windows to latest available telemetry date if no rows exist in the past 30 days
    latest_date = (await db.execute(select(func.max(AnalyticsData.date)))).scalar()
    anchor_date = today
    if latest_date and latest_date < (today - timedelta(days=7)):
        anchor_date = latest_date

    week_ago = anchor_date - timedelta(days=7)
    period_start = _period_start_date(period, anchor_date)

    # Get latest day's stats (anchored)
    today_stats = (await db.execute(select(AnalyticsData).where(AnalyticsData.date == anchor_date))).scalar_one_or_none()

    # Get weekly stats
    weekly_stats = (await db.execute(
        select(
            func.sum(AnalyticsData.daily_sales),
            func.sum(AnalyticsData.revenue),
            func.sum(AnalyticsData.expenses),
            func.sum(AnalyticsData.profit)
        ).where(AnalyticsData.date >= week_ago)
    )).first()

    # Get period stats
    period_query = select(
        func.sum(AnalyticsData.daily_sales),
        func.sum(AnalyticsData.revenue),
        func.sum(AnalyticsData.expenses),
        func.sum(AnalyticsData.profit),
        func.sum(AnalyticsData.visitors)
    )
    if period_start is not None:
        period_query = period_query.where(AnalyticsData.date >= period_start)
    monthly_stats = (await db.execute(period_query)).first()

    # Get latest traffic, country, device stats
    latest_stats = (await db.execute(select(AnalyticsData).order_by(AnalyticsData.date.desc()).limit(1))).scalar_one_or_none()

    chart_query = select(AnalyticsData)
    if period_start is not None:
        chart_query = chart_query.where(AnalyticsData.date >= period_start)
    chart_res = await db.execute(chart_query.order_by(AnalyticsData.date.desc()).limit(60))
    chart_data = list(chart_res.scalars().all())
    chart_data.reverse()
    formatted_chart_data = [
        {"name": d.date.strftime("%b %d"), "revenue": float(d.revenue), "expenses": float(d.expenses), "profit": float(d.profit)}
        for d in chart_data
    ]

    return {
        "success": True,
        "message": "Analytics fetched successfully.",
        "data": {
            "daily_sales": float(today_stats.daily_sales) if today_stats else 0,
            "weekly_sales": float(weekly_stats[0] or 0),
            "monthly_sales": float(monthly_stats[0] or 0),
            "revenue": float(monthly_stats[1] or 0),
            "expenses": float(monthly_stats[2] or 0),
            "profit": float(monthly_stats[3] or 0),
            "visitors": int(monthly_stats[4] or 0),
            "conversion_rate": float(latest_stats.conversion_rate) if latest_stats else 0.0,
            "traffic_sources": latest_stats.traffic_sources if latest_stats else {},
            "country_statistics": latest_stats.country_statistics if latest_stats else {},
            "device_statistics": latest_stats.device_statistics if latest_stats else {},
            "charts_data": formatted_chart_data
        },
        "errors": None
    }


@router.get("/export/{export_format}", status_code=status.HTTP_200_OK)
async def export_analytics_report(
    export_format: str,
    period: str = Query("month"),
    db: AsyncSession = Depends(get_db_session),
    current_user: User = Depends(get_current_active_user)
):
    """Export live analytics time-series data as CSV or JSON."""
    from app.models.commerce import AnalyticsData

    period_start = _period_start_date(period, datetime.now(timezone.utc).date())
    q = select(AnalyticsData).order_by(AnalyticsData.date.asc())
    if period_start is not None:
        q = q.where(AnalyticsData.date >= period_start)
    rows = (await db.execute(q)).scalars().all()

    fmt = export_format.lower()
    if fmt == "json":
        payload = [
            {
                "date": r.date.isoformat(),
                "daily_sales": float(r.daily_sales),
                "revenue": float(r.revenue),
                "expenses": float(r.expenses),
                "profit": float(r.profit),
                "visitors": int(r.visitors),
            }
            for r in rows
        ]
        return Response(
            content=json.dumps(payload, indent=2),
            media_type="application/json",
            headers={"Content-Disposition": f"attachment; filename=analytics_{period}.json"},
        )

    csv_lines = ["Date,Daily Sales,Revenue,Expenses,Profit,Visitors"]
    for r in rows:
        csv_lines.append(
            f"{r.date.isoformat()},{float(r.daily_sales)},{float(r.revenue)},{float(r.expenses)},{float(r.profit)},{int(r.visitors)}"
        )
    return Response(
        content="\n".join(csv_lines),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=analytics_{period}.csv"},
    )
