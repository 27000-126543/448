from typing import Optional
from datetime import datetime
from fastapi import APIRouter, Depends, Query
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.schemas.common import APIResponse, success_response
from app.services.report_service import ReportService

router = APIRouter(prefix="/reports", tags=["运营报表"])


@router.post("/daily/generate", response_model=APIResponse)
async def generate_daily_report(
    report_date: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
):
    if not report_date:
        report_date = datetime.now().strftime("%Y-%m-%d")
    report = await ReportService.generate_daily_report(db, report_date)
    return success_response(report, "日报生成成功")


@router.post("/monthly/generate", response_model=APIResponse)
async def generate_monthly_report(
    year: int,
    month: int,
    db: AsyncSession = Depends(get_db),
):
    report = await ReportService.generate_monthly_report(db, year, month)
    return success_response(report, "月报生成成功")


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
    from sqlalchemy import select
    from app.models.exception import DailyReport

    result = await db.execute(select(DailyReport).where(DailyReport.report_date == report_date))
    report = result.scalar_one_or_none()
    if not report:
        report = await ReportService.generate_daily_report(db, report_date)
    return success_response(report)


@router.get("/statistics", response_model=APIResponse)
async def get_report_statistics(
    start_date: str,
    end_date: str,
    route: Optional[str] = None,
    shipper_id: Optional[int] = None,
    mode: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
):
    filters = {}
    if route:
        filters["route"] = route
    if shipper_id:
        filters["shipper_id"] = shipper_id
    if mode:
        filters["mode"] = mode

    stats = await ReportService.get_report_statistics(db, start_date, end_date, filters)
    return success_response(stats)


@router.get("/export")
async def export_report_excel(
    report_type: str = Query("daily", pattern="^(daily|monthly)$"),
    report_date: Optional[str] = None,
    year: Optional[int] = None,
    month: Optional[int] = None,
    route: Optional[str] = None,
    shipper_id: Optional[int] = None,
    db: AsyncSession = Depends(get_db),
):
    report_data = {}
    if report_type == "daily" and report_date:
        from sqlalchemy import select
        from app.models.exception import DailyReport
        result = await db.execute(select(DailyReport).where(DailyReport.report_date == report_date))
        report = result.scalar_one_or_none()
        if not report:
            report = await ReportService.generate_daily_report(db, report_date)
        report_data = {
            "type": "daily",
            "report": report,
        }
    elif report_type == "monthly" and year and month:
        from sqlalchemy import select
        from app.models.exception import MonthlyReport
        report_key = f"{year}-{month:02d}"
        result = await db.execute(select(MonthlyReport).where(MonthlyReport.report_month == report_key))
        report = result.scalar_one_or_none()
        if not report:
            report = await ReportService.generate_monthly_report(db, year, month)
        report_data = {
            "type": "monthly",
            "report": report,
        }

    filters = {}
    if route:
        filters["route"] = route
    if shipper_id:
        filters["shipper_id"] = shipper_id

    file_path = await ReportService.export_report_to_excel(report_data, filters)
    return FileResponse(
        file_path,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        filename=f"多式联运运营报表_{datetime.now().strftime('%Y%m%d')}.xlsx",
    )
