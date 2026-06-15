import os
import tempfile
from typing import Optional
from datetime import datetime, date
from fastapi import APIRouter, Depends, Query
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.schemas.common import APIResponse, success_response
from app.services.report_service import ReportService

router = APIRouter(tags=["运营报表"])


def _parse_date(date_str: Optional[str]) -> date:
    if not date_str:
        return date.today()
    try:
        return datetime.strptime(date_str, "%Y-%m-%d").date()
    except ValueError:
        return date.today()


@router.post("/daily/generate", response_model=APIResponse)
async def generate_daily_report(
    report_date: Optional[str] = Query(None, description="报表日期，格式 yyyy-MM-dd，默认当天"),
    db: AsyncSession = Depends(get_db),
):
    report_date_obj = _parse_date(report_date)
    report = await ReportService.generate_daily_report(db, report_date_obj)
    return success_response(report, f"日报生成成功 - {report_date_obj.strftime('%Y-%m-%d')}")


@router.post("/monthly/generate", response_model=APIResponse)
async def generate_monthly_report(
    year: Optional[int] = Query(None, description="年份，默认当年"),
    month: Optional[int] = Query(None, description="月份 1-12，默认当月"),
    db: AsyncSession = Depends(get_db),
):
    today = date.today()
    if year is None:
        year = today.year
    if month is None:
        month = today.month
    report = await ReportService.generate_monthly_report(db, year, month)
    return success_response(report, f"月报生成成功 - {year}年{month}月")


@router.get("/daily", response_model=APIResponse)
async def get_daily_reports(
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    from sqlalchemy import select, func, and_
    from app.models.exception import DailyReport

    stmt = select(DailyReport)
    conditions = []
    if start_date:
        conditions.append(DailyReport.report_date >= start_date)
    if end_date:
        conditions.append(DailyReport.report_date <= end_date)
    if conditions:
        stmt = stmt.where(and_(*conditions))

    count_stmt = select(func.count()).select_from(stmt.subquery())
    total = (await db.execute(count_stmt)).scalar()

    stmt = stmt.order_by(DailyReport.report_date.desc())
    stmt = stmt.offset((page - 1) * page_size).limit(page_size)
    result = await db.execute(stmt)
    reports = list(result.scalars().all())

    return success_response({
        "items": reports,
        "total": total,
        "page": page,
        "page_size": page_size,
    })


@router.get("/daily/{report_date}", response_model=APIResponse)
async def get_daily_report(
    report_date: str,
    db: AsyncSession = Depends(get_db),
):
    report_date_obj = _parse_date(report_date)
    from sqlalchemy import select
    from app.models.exception import DailyReport

    result = await db.execute(
        select(DailyReport).where(DailyReport.report_date == report_date_obj.strftime("%Y-%m-%d"))
    )
    report = result.scalar_one_or_none()
    if not report:
        report = await ReportService.generate_daily_report(db, report_date_obj)
    return success_response(report)


@router.get("/statistics", response_model=APIResponse)
async def get_report_statistics(
    start_date: str = Query(..., description="开始日期，格式 yyyy-MM-dd"),
    end_date: str = Query(..., description="结束日期，格式 yyyy-MM-dd"),
    route: Optional[str] = None,
    shipper_id: Optional[int] = None,
    mode: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
):
    start_date_obj = _parse_date(start_date)
    end_date_obj = _parse_date(end_date)

    filters = {}
    if route:
        filters["route"] = route
    if shipper_id:
        filters["shipper_id"] = shipper_id
    if mode:
        filters["mode"] = mode

    stats = await ReportService.get_report_statistics(db, start_date_obj, end_date_obj, filters)
    return success_response(stats)


@router.get("/export")
async def export_report_excel(
    report_type: str = Query("daily", pattern="^(daily|monthly)$", description="报表类型：daily 日报 / monthly 月报"),
    report_date: Optional[str] = Query(None, description="日报日期，格式 yyyy-MM-dd"),
    year: Optional[int] = Query(None, description="月报年份"),
    month: Optional[int] = Query(None, description="月报月份"),
    route: Optional[str] = None,
    shipper_id: Optional[int] = None,
    db: AsyncSession = Depends(get_db),
):
    report_data = {}
    report_date_label = datetime.now().strftime("%Y%m%d")
    filters = {}

    if report_type == "daily":
        rpt_date = _parse_date(report_date)
        report_date_label = rpt_date.strftime("%Y%m%d")
        from sqlalchemy import select
        from app.models.exception import DailyReport

        result = await db.execute(
            select(DailyReport).where(DailyReport.report_date == rpt_date.strftime("%Y-%m-%d"))
        )
        report = result.scalar_one_or_none()
        if not report:
            report = await ReportService.generate_daily_report(db, rpt_date)

        report_data = {
            "type": "daily",
            "report_date": rpt_date.strftime("%Y-%m-%d"),
            "report": report,
        }
        if route:
            filters["route"] = route
        if shipper_id:
            filters["shipper_id"] = shipper_id
    elif report_type == "monthly":
        today = date.today()
        y = year or today.year
        m = month or today.month
        report_date_label = f"{y}{m:02d}"
        from sqlalchemy import select
        from app.models.exception import MonthlyReport

        month_key = f"{y}-{m:02d}"
        result = await db.execute(
            select(MonthlyReport).where(MonthlyReport.report_month == month_key)
        )
        report = result.scalar_one_or_none()
        if not report:
            report = await ReportService.generate_monthly_report(db, y, m)

        report_data = {
            "type": "monthly",
            "report_month": month_key,
            "report": report,
        }
        if route:
            filters["route"] = route
        if shipper_id:
            filters["shipper_id"] = shipper_id

    filters["start_date"] = report_date
    filters["end_date"] = report_date

    excel_bytes = ReportService.export_report_to_excel(report_data, filters)

    filename = f"多式联运运营报表_{report_date_label}.xlsx"

    return StreamingResponse(
        iter([excel_bytes]),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": f"attachment; filename={filename.encode('utf-8').decode('latin-1')}",
            "Content-Type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        },
    )
