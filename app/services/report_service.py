import io
from typing import Optional, Dict, Any, List
from datetime import datetime, date, timedelta
from sqlalchemy import select, func, and_, or_, extract
from sqlalchemy.ext.asyncio import AsyncSession
from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
from openpyxl.utils import get_column_letter

from app.models.exception import DailyReport, MonthlyReport
from app.models.order import Order
from app.models.transport import TransportSegment
from app.models.handover import Handover
from app.models.customs import CustomsDeclaration
from app.models.settlement import Settlement, SettlementItem
from app.models.exception import TransportException
from app.schemas.common import OrderStatus, TransportMode, SettlementStatus, CustomsStatus


class ReportService:

    @staticmethod
    async def generate_daily_report(
        db: AsyncSession,
        report_date: date,
    ) -> DailyReport:
        start_time = datetime.combine(report_date, datetime.min.time())
        end_time = datetime.combine(report_date, datetime.max.time())

        total_orders_stmt = select(func.count(Order.id)).where(
            Order.created_at <= end_time
        )
        total_orders_result = await db.execute(total_orders_stmt)
        total_orders = total_orders_result.scalar() or 0

        new_orders_stmt = select(func.count(Order.id)).where(
            and_(Order.created_at >= start_time, Order.created_at <= end_time)
        )
        new_orders_result = await db.execute(new_orders_stmt)
        new_orders = new_orders_result.scalar() or 0

        completed_orders_stmt = select(func.count(Order.id)).where(
            and_(
                Order.updated_at >= start_time,
                Order.updated_at <= end_time,
                Order.status == OrderStatus.COMPLETED.value,
            )
        )
        completed_orders_result = await db.execute(completed_orders_stmt)
        completed_orders = completed_orders_result.scalar() or 0

        cancelled_orders_stmt = select(func.count(Order.id)).where(
            and_(
                Order.updated_at >= start_time,
                Order.updated_at <= end_time,
                Order.status == OrderStatus.CANCELLED.value,
            )
        )
        cancelled_orders_result = await db.execute(cancelled_orders_stmt)
        cancelled_orders = cancelled_orders_result.scalar() or 0

        exception_orders_stmt = select(func.count(Order.id)).where(
            and_(
                Order.updated_at >= start_time,
                Order.updated_at <= end_time,
                Order.status == OrderStatus.EXCEPTION.value,
            )
        )
        exception_orders_result = await db.execute(exception_orders_stmt)
        exception_orders = exception_orders_result.scalar() or 0

        in_transit_orders_stmt = select(func.count(Order.id)).where(
            Order.status == OrderStatus.IN_TRANSIT.value
        )
        in_transit_orders_result = await db.execute(in_transit_orders_stmt)
        in_transit_orders = in_transit_orders_result.scalar() or 0

        mode_stats: Dict[str, Any] = {}
        for mode in [TransportMode.ROAD, TransportMode.RAIL, TransportMode.WATER, TransportMode.AIR]:
            mode_val = mode.value
            mode_orders_stmt = select(func.count(Order.id)).where(
                and_(
                    Order.id.in_(
                        select(TransportSegment.order_id).where(
                            TransportSegment.mode == mode_val
                        )
                    ),
                    Order.created_at <= end_time,
                )
            )
            mode_result = await db.execute(mode_orders_stmt)
            mode_count = mode_result.scalar() or 0
            mode_stats[f"{mode_val}_orders"] = mode_count

            on_time_stmt = select(func.count(TransportSegment.id)).where(
                and_(
                    TransportSegment.mode == mode_val,
                    TransportSegment.status == "completed",
                    TransportSegment.actual_arrival_time.is_not(None),
                    TransportSegment.actual_arrival_time
                    <= TransportSegment.planned_arrival_time,
                )
            )
            on_time_result = await db.execute(on_time_stmt)
            on_time_count = on_time_result.scalar() or 0

            total_completed_stmt = select(func.count(TransportSegment.id)).where(
                and_(
                    TransportSegment.mode == mode_val,
                    TransportSegment.status == "completed",
                )
            )
            total_completed_result = await db.execute(total_completed_stmt)
            total_completed = total_completed_result.scalar() or 0

            on_time_rate = 0.0
            if total_completed > 0:
                on_time_rate = round(on_time_count / total_completed * 100, 2)
            mode_stats[f"{mode_val}_on_time_rate"] = on_time_rate

        all_completed_stmt = select(func.count(TransportSegment.id)).where(
            TransportSegment.status == "completed"
        )
        all_completed_result = await db.execute(all_completed_stmt)
        all_completed = all_completed_result.scalar() or 0

        all_on_time_stmt = select(func.count(TransportSegment.id)).where(
            and_(
                TransportSegment.status == "completed",
                TransportSegment.actual_arrival_time.is_not(None),
                TransportSegment.actual_arrival_time
                <= TransportSegment.planned_arrival_time,
            )
        )
        all_on_time_result = await db.execute(all_on_time_stmt)
        all_on_time = all_on_time_result.scalar() or 0

        overall_on_time_rate = 0.0
        if all_completed > 0:
            overall_on_time_rate = round(all_on_time / all_completed * 100, 2)

        handover_stmt = select(Handover).where(
            and_(
                Handover.actual_handover_end_time >= start_time,
                Handover.actual_handover_end_time <= end_time,
                Handover.status == "completed",
            )
        )
        handover_result = await db.execute(handover_stmt)
        handovers = list(handover_result.scalars().all())
        total_handover_count = len(handovers)

        avg_handover_time = 0.0
        if handovers:
            durations = [
                h.handover_duration_minutes
                for h in handovers
                if h.handover_duration_minutes
            ]
            if durations:
                avg_handover_time = round(sum(durations) / len(durations), 2)

        handover_exception_stmt = select(func.count(Handover.id)).where(
            and_(
                Handover.updated_at >= start_time,
                Handover.updated_at <= end_time,
                Handover.has_exception == True,
            )
        )
        handover_exc_result = await db.execute(handover_exception_stmt)
        handover_exception_count = handover_exc_result.scalar() or 0

        handover_exception_rate = 0.0
        if total_handover_count > 0:
            handover_exception_rate = round(
                handover_exception_count / total_handover_count * 100, 2
            )

        customs_declarations_stmt = select(func.count(CustomsDeclaration.id)).where(
            and_(
                CustomsDeclaration.created_at >= start_time,
                CustomsDeclaration.created_at <= end_time,
            )
        )
        customs_dec_result = await db.execute(customs_declarations_stmt)
        customs_declarations = customs_dec_result.scalar() or 0

        customs_cleared_stmt = select(func.count(CustomsDeclaration.id)).where(
            and_(
                CustomsDeclaration.updated_at >= start_time,
                CustomsDeclaration.updated_at <= end_time,
                CustomsDeclaration.status == CustomsStatus.CLEARED.value,
            )
        )
        customs_cleared_result = await db.execute(customs_cleared_stmt)
        customs_cleared = customs_cleared_result.scalar() or 0

        customs_pending_stmt = select(func.count(CustomsDeclaration.id)).where(
            CustomsDeclaration.status.in_(
                [
                    CustomsStatus.PENDING_SUBMISSION.value,
                    CustomsStatus.UNDER_REVIEW.value,
                    CustomsStatus.DOCUMENTS_MISSING.value,
                    CustomsStatus.MANUAL_REVIEW.value,
                ]
            )
        )
        customs_pending_result = await db.execute(customs_pending_stmt)
        customs_pending = customs_pending_result.scalar() or 0

        customs_cleared_all_stmt = select(CustomsDeclaration).where(
            and_(
                CustomsDeclaration.status == CustomsStatus.CLEARED.value,
                CustomsDeclaration.clearance_time.is_not(None),
                CustomsDeclaration.submission_time.is_not(None),
            )
        )
        customs_cleared_all_result = await db.execute(customs_cleared_all_stmt)
        customs_cleared_all = list(customs_cleared_all_result.scalars().all())

        customs_avg_duration = 0.0
        if customs_cleared_all:
            durations = []
            for cd in customs_cleared_all:
                if cd.clearance_time and cd.submission_time:
                    duration = (cd.clearance_time - cd.submission_time).total_seconds() / 3600
                    durations.append(duration)
            if durations:
                customs_avg_duration = round(sum(durations) / len(durations), 2)

        customs_exception_stmt = select(func.count(CustomsDeclaration.id)).where(
            and_(
                CustomsDeclaration.updated_at >= start_time,
                CustomsDeclaration.updated_at <= end_time,
                CustomsDeclaration.status == CustomsStatus.REJECTED.value,
            )
        )
        customs_exc_result = await db.execute(customs_exception_stmt)
        customs_exception_count = customs_exc_result.scalar() or 0

        total_settlement_stmt = select(func.sum(Settlement.final_amount)).where(
            and_(
                Settlement.created_at >= start_time,
                Settlement.created_at <= end_time,
            )
        )
        total_settlement_result = await db.execute(total_settlement_stmt)
        total_settlement_amount = total_settlement_result.scalar() or 0.0

        settlement_generated_stmt = select(func.count(Settlement.id)).where(
            and_(
                Settlement.created_at >= start_time,
                Settlement.created_at <= end_time,
                Settlement.status == SettlementStatus.GENERATED.value,
            )
        )
        settlement_gen_result = await db.execute(settlement_generated_stmt)
        settlement_generated = settlement_gen_result.scalar() or 0

        settlement_confirmed_stmt = select(func.count(Settlement.id)).where(
            and_(
                Settlement.updated_at >= start_time,
                Settlement.updated_at <= end_time,
                Settlement.status == SettlementStatus.CONFIRMED.value,
            )
        )
        settlement_conf_result = await db.execute(settlement_confirmed_stmt)
        settlement_confirmed = settlement_conf_result.scalar() or 0

        settlement_disputed_stmt = select(func.count(Settlement.id)).where(
            and_(
                Settlement.updated_at >= start_time,
                Settlement.updated_at <= end_time,
                Settlement.status == SettlementStatus.DISPUTED.value,
            )
        )
        settlement_disp_result = await db.execute(settlement_disputed_stmt)
        settlement_disputed = settlement_disp_result.scalar() or 0

        settlement_paid_stmt = select(func.count(Settlement.id)).where(
            and_(
                Settlement.paid_at >= start_time,
                Settlement.paid_at <= end_time,
                Settlement.status == SettlementStatus.PAID.value,
            )
        )
        settlement_paid_result = await db.execute(settlement_paid_stmt)
        settlement_paid = settlement_paid_result.scalar() or 0

        all_settlement_stmt = select(func.count(Settlement.id)).where(
            Settlement.created_at <= end_time
        )
        all_settlement_result = await db.execute(all_settlement_stmt)
        all_settlement = all_settlement_result.scalar() or 0

        settlement_rate = 0.0
        if all_settlement > 0:
            settlement_rate = round(
                (settlement_confirmed + settlement_paid) / all_settlement * 100, 2
            )

        delay_exc_stmt = select(func.count(TransportException.id)).where(
            and_(
                TransportException.created_at >= start_time,
                TransportException.created_at <= end_time,
                TransportException.exception_type == "delay",
            )
        )
        delay_result = await db.execute(delay_exc_stmt)
        delay_exceptions = delay_result.scalar() or 0

        damage_exc_stmt = select(func.count(TransportException.id)).where(
            and_(
                TransportException.created_at >= start_time,
                TransportException.created_at <= end_time,
                TransportException.exception_type == "damage",
            )
        )
        damage_result = await db.execute(damage_exc_stmt)
        damage_exceptions = damage_result.scalar() or 0

        deviation_exc_stmt = select(func.count(TransportException.id)).where(
            and_(
                TransportException.created_at >= start_time,
                TransportException.created_at <= end_time,
                TransportException.exception_type == "deviation",
            )
        )
        deviation_result = await db.execute(deviation_exc_stmt)
        deviation_exceptions = deviation_result.scalar() or 0

        exist_stmt = select(DailyReport).where(
            DailyReport.report_date == report_date.strftime("%Y-%m-%d")
        )
        exist_result = await db.execute(exist_stmt)
        report = exist_result.scalar_one_or_none()

        report_data = {
            "report_date": report_date.strftime("%Y-%m-%d"),
            "total_orders": total_orders,
            "new_orders": new_orders,
            "completed_orders": completed_orders,
            "cancelled_orders": cancelled_orders,
            "exception_orders": exception_orders,
            "in_transit_orders": in_transit_orders,
            "road_orders": mode_stats.get("road_orders", 0),
            "rail_orders": mode_stats.get("rail_orders", 0),
            "water_orders": mode_stats.get("water_orders", 0),
            "air_orders": mode_stats.get("air_orders", 0),
            "road_on_time_rate": mode_stats.get("road_on_time_rate", 0),
            "rail_on_time_rate": mode_stats.get("rail_on_time_rate", 0),
            "water_on_time_rate": mode_stats.get("water_on_time_rate", 0),
            "air_on_time_rate": mode_stats.get("air_on_time_rate", 0),
            "overall_on_time_rate": overall_on_time_rate,
            "average_handover_time_minutes": avg_handover_time,
            "total_handover_count": total_handover_count,
            "handover_exception_count": handover_exception_count,
            "handover_exception_rate": handover_exception_rate,
            "customs_declarations": customs_declarations,
            "customs_cleared": customs_cleared,
            "customs_pending": customs_pending,
            "customs_avg_duration_hours": customs_avg_duration,
            "customs_exception_count": customs_exception_count,
            "total_settlement_amount": float(total_settlement_amount or 0),
            "settlement_generated": settlement_generated,
            "settlement_confirmed": settlement_confirmed,
            "settlement_disputed": settlement_disputed,
            "settlement_paid": settlement_paid,
            "settlement_rate": settlement_rate,
            "delay_exceptions": delay_exceptions,
            "damage_exceptions": damage_exceptions,
            "deviation_exceptions": deviation_exceptions,
            "reassignment_count": 0,
            "reassignment_success_rate": 0.0,
        }

        if report:
            for key, value in report_data.items():
                setattr(report, key, value)
            report.generated_at = datetime.utcnow()
        else:
            report = DailyReport(**report_data)
            db.add(report)

        await db.commit()
        await db.refresh(report)

        return report

    @staticmethod
    async def generate_monthly_report(
        db: AsyncSession,
        year: int,
        month: int,
    ) -> MonthlyReport:
        report_month = f"{year:04d}-{month:02d}"
        start_date = date(year, month, 1)
        if month == 12:
            end_date = date(year + 1, 1, 1) - timedelta(days=1)
        else:
            end_date = date(year, month + 1, 1) - timedelta(days=1)

        start_time = datetime.combine(start_date, datetime.min.time())
        end_time = datetime.combine(end_date, datetime.max.time())

        total_orders_stmt = select(func.count(Order.id)).where(
            and_(Order.created_at >= start_time, Order.created_at <= end_time)
        )
        total_result = await db.execute(total_orders_stmt)
        total_orders = total_result.scalar() or 0

        completed_orders_stmt = select(func.count(Order.id)).where(
            and_(
                Order.status == OrderStatus.COMPLETED.value,
                Order.updated_at >= start_time,
                Order.updated_at <= end_time,
            )
        )
        completed_result = await db.execute(completed_orders_stmt)
        completed_orders = completed_result.scalar() or 0

        total_revenue_stmt = select(func.sum(Settlement.final_amount)).where(
            and_(
                Settlement.created_at >= start_time,
                Settlement.created_at <= end_time,
                Settlement.status.in_(
                    [SettlementStatus.CONFIRMED.value, SettlementStatus.PAID.value]
                ),
            )
        )
        revenue_result = await db.execute(total_revenue_stmt)
        total_revenue = float(revenue_result.scalar() or 0.0)

        all_completed_stmt = select(func.count(TransportSegment.id)).where(
            and_(
                TransportSegment.status == "completed",
                TransportSegment.actual_arrival_time >= start_time,
                TransportSegment.actual_arrival_time <= end_time,
            )
        )
        all_completed_result = await db.execute(all_completed_stmt)
        all_completed = all_completed_result.scalar() or 0

        all_on_time_stmt = select(func.count(TransportSegment.id)).where(
            and_(
                TransportSegment.status == "completed",
                TransportSegment.actual_arrival_time.is_not(None),
                TransportSegment.actual_arrival_time
                <= TransportSegment.planned_arrival_time,
                TransportSegment.actual_arrival_time >= start_time,
                TransportSegment.actual_arrival_time <= end_time,
            )
        )
        all_on_time_result = await db.execute(all_on_time_stmt)
        all_on_time = all_on_time_result.scalar() or 0

        overall_on_time_rate = 0.0
        if all_completed > 0:
            overall_on_time_rate = round(all_on_time / all_completed * 100, 2)

        mode_stats: Dict[str, Any] = {}
        for mode in [TransportMode.ROAD, TransportMode.RAIL, TransportMode.WATER, TransportMode.AIR]:
            mode_val = mode.value
            mode_orders_stmt = select(func.count(Order.id)).where(
                and_(
                    Order.id.in_(
                        select(TransportSegment.order_id).where(
                            TransportSegment.mode == mode_val
                        )
                    ),
                    Order.created_at >= start_time,
                    Order.created_at <= end_time,
                )
            )
            mode_result = await db.execute(mode_orders_stmt)
            mode_count = mode_result.scalar() or 0

            mode_cost_stmt = select(func.sum(SettlementItem.amount)).where(
                and_(
                    SettlementItem.mode == mode_val,
                    SettlementItem.settlement_id.in_(
                        select(Settlement.id).where(
                            and_(
                                Settlement.created_at >= start_time,
                                Settlement.created_at <= end_time,
                            )
                        )
                    ),
                )
            )
            mode_cost_result = await db.execute(mode_cost_stmt)
            mode_cost = float(mode_cost_result.scalar() or 0.0)

            mode_stats[mode_val] = {
                "orders": mode_count,
                "revenue": mode_cost,
            }

        exist_stmt = select(MonthlyReport).where(MonthlyReport.report_month == report_month)
        exist_result = await db.execute(exist_stmt)
        report = exist_result.scalar_one_or_none()

        report_data = {
            "report_month": report_month,
            "total_orders": total_orders,
            "completed_orders": completed_orders,
            "total_revenue": total_revenue,
            "overall_on_time_rate": overall_on_time_rate,
            "customer_satisfaction_rate": 0.0,
            "mode_stats": mode_stats,
            "route_stats": {},
            "shipper_stats": {},
        }

        if report:
            for key, value in report_data.items():
                setattr(report, key, value)
            report.generated_at = datetime.utcnow()
        else:
            report = MonthlyReport(**report_data)
            db.add(report)

        await db.commit()
        await db.refresh(report)

        return report

    @staticmethod
    def export_report_to_excel(
        report_data: Dict[str, Any],
        filters: Optional[Dict[str, Any]] = None,
    ) -> bytes:
        wb = Workbook()
        ws = wb.active
        ws.title = "运营报表"

        header_font = Font(name="微软雅黑", size=12, bold=True, color="FFFFFF")
        header_fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
        header_alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell_alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        thin_border = Border(
            left=Side(style="thin"),
            right=Side(style="thin"),
            top=Side(style="thin"),
            bottom=Side(style="thin"),
        )

        ws.merge_cells("A1:L1")
        ws["A1"] = "多式联运运营报表"
        ws["A1"].font = Font(name="微软雅黑", size=16, bold=True)
        ws["A1"].alignment = Alignment(horizontal="center", vertical="center")

        filter_row = 3
        filter_col = 1
        if filters:
            ws.cell(row=filter_row, column=filter_col, value="筛选条件:")
            ws.cell(row=filter_row, column=filter_col).font = Font(bold=True)
            filter_col += 1
            filter_text_parts = []
            if filters.get("route"):
                filter_text_parts.append(f"线路: {filters['route']}")
            if filters.get("shipper"):
                filter_text_parts.append(f"货主: {filters['shipper']}")
            if filters.get("month"):
                filter_text_parts.append(f"月份: {filters['month']}")
            if filters.get("start_date"):
                filter_text_parts.append(f"开始日期: {filters['start_date']}")
            if filters.get("end_date"):
                filter_text_parts.append(f"结束日期: {filters['end_date']}")
            ws.cell(row=filter_row, column=filter_col, value="; ".join(filter_text_parts) or "无")

        headers = [
            "指标类别", "指标名称", "数值", "单位",
            "指标类别", "指标名称", "数值", "单位",
            "指标类别", "指标名称", "数值", "单位",
        ]

        header_row = 5
        for col, header in enumerate(headers, start=1):
            cell = ws.cell(row=header_row, column=col, value=header)
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = header_alignment
            cell.border = thin_border

        metrics_groups = [
            ("订单统计", "总订单数", report_data.get("total_orders", 0), "单"),
            ("订单统计", "新增订单", report_data.get("new_orders", 0), "单"),
            ("订单统计", "已完成订单", report_data.get("completed_orders", 0), "单"),
            ("订单统计", "取消订单", report_data.get("cancelled_orders", 0), "单"),
            ("订单统计", "异常订单", report_data.get("exception_orders", 0), "单"),
            ("订单统计", "在途订单", report_data.get("in_transit_orders", 0), "单"),
            ("运输方式", "公路运输订单", report_data.get("road_orders", 0), "单"),
            ("运输方式", "铁路运输订单", report_data.get("rail_orders", 0), "单"),
            ("运输方式", "水路运输订单", report_data.get("water_orders", 0), "单"),
            ("运输方式", "航空运输订单", report_data.get("air_orders", 0), "单"),
            ("准时率", "公路准时率", report_data.get("road_on_time_rate", 0), "%"),
            ("准时率", "铁路准时率", report_data.get("rail_on_time_rate", 0), "%"),
            ("准时率", "水路准时率", report_data.get("water_on_time_rate", 0), "%"),
            ("准时率", "航空准时率", report_data.get("air_on_time_rate", 0), "%"),
            ("准时率", "整体准时率", report_data.get("overall_on_time_rate", 0), "%"),
            ("换装效率", "平均换装时间", report_data.get("average_handover_time_minutes", 0), "分钟"),
            ("换装效率", "交接总数", report_data.get("total_handover_count", 0), "次"),
            ("换装效率", "交接异常数", report_data.get("handover_exception_count", 0), "次"),
            ("换装效率", "交接异常率", report_data.get("handover_exception_rate", 0), "%"),
            ("通关统计", "申报数量", report_data.get("customs_declarations", 0), "票"),
            ("通关统计", "已通关", report_data.get("customs_cleared", 0), "票"),
            ("通关统计", "待处理", report_data.get("customs_pending", 0), "票"),
            ("通关统计", "平均通关时长", report_data.get("customs_avg_duration_hours", 0), "小时"),
            ("通关统计", "通关异常数", report_data.get("customs_exception_count", 0), "票"),
            ("费用结算", "结算总金额", report_data.get("total_settlement_amount", 0), "元"),
            ("费用结算", "已生成结算单", report_data.get("settlement_generated", 0), "单"),
            ("费用结算", "已确认结算", report_data.get("settlement_confirmed", 0), "单"),
            ("费用结算", "争议结算", report_data.get("settlement_disputed", 0), "单"),
            ("费用结算", "已支付", report_data.get("settlement_paid", 0), "单"),
            ("费用结算", "结算完成率", report_data.get("settlement_rate", 0), "%"),
            ("异常统计", "延误异常", report_data.get("delay_exceptions", 0), "起"),
            ("异常统计", "货损异常", report_data.get("damage_exceptions", 0), "起"),
            ("异常统计", "偏离异常", report_data.get("deviation_exceptions", 0), "起"),
        ]

        row = header_row + 1
        for i in range(0, len(metrics_groups), 3):
            col_group = 1
            for j in range(3):
                if i + j < len(metrics_groups):
                    category, name, value, unit = metrics_groups[i + j]
                    ws.cell(row=row, column=col_group, value=category).border = thin_border
                    ws.cell(row=row, column=col_group + 1, value=name).border = thin_border
                    ws.cell(row=row, column=col_group + 2, value=value).border = thin_border
                    ws.cell(row=row, column=col_group + 3, value=unit).border = thin_border
                    for c in range(col_group, col_group + 4):
                        ws.cell(row=row, column=c).alignment = cell_alignment
                col_group += 4
            row += 1

        for col_idx in range(1, 13):
            ws.column_dimensions[get_column_letter(col_idx)].width = 18
        ws.row_dimensions[1].height = 30
        ws.row_dimensions[header_row].height = 25

        output = io.BytesIO()
        wb.save(output)
        output.seek(0)

        return output.getvalue()

    @staticmethod
    async def get_report_statistics(
        db: AsyncSession,
        start_date: date,
        end_date: date,
        filters: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        start_time = datetime.combine(start_date, datetime.min.time())
        end_time = datetime.combine(end_date, datetime.max.time())

        stats: Dict[str, Any] = {
            "period": {
                "start_date": start_date.strftime("%Y-%m-%d"),
                "end_date": end_date.strftime("%Y-%m-%d"),
            },
            "filters": filters or {},
        }

        order_conditions = [
            Order.created_at >= start_time,
            Order.created_at <= end_time,
        ]

        if filters and filters.get("shipper_id"):
            order_conditions.append(Order.shipper_id == filters["shipper_id"])

        orders_stmt = select(Order).where(and_(*order_conditions))
        orders_result = await db.execute(orders_stmt)
        orders = list(orders_result.scalars().all())
        order_ids = [o.id for o in orders]

        stats["total_orders"] = len(orders)
        stats["completed_orders"] = len(
            [o for o in orders if o.status == OrderStatus.COMPLETED.value]
        )
        stats["cancelled_orders"] = len(
            [o for o in orders if o.status == OrderStatus.CANCELLED.value]
        )
        stats["exception_orders"] = len(
            [o for o in orders if o.status == OrderStatus.EXCEPTION.value]
        )

        segment_conditions = [TransportSegment.order_id.in_(order_ids)]
        if filters and filters.get("mode"):
            segment_conditions.append(TransportSegment.mode == filters["mode"])

        segments_stmt = select(TransportSegment).where(and_(*segment_conditions))
        segments_result = await db.execute(segments_stmt)
        segments = list(segments_result.scalars().all())

        completed_segments = [s for s in segments if s.status == "completed"]
        on_time_segments = [
            s for s in completed_segments
            if s.actual_arrival_time and s.planned_arrival_time
            and s.actual_arrival_time <= s.planned_arrival_time
        ]

        stats["total_segments"] = len(segments)
        stats["completed_segments"] = len(completed_segments)
        stats["on_time_rate"] = (
            round(len(on_time_segments) / len(completed_segments) * 100, 2)
            if completed_segments else 0.0
        )

        handover_conditions = [
            Handover.order_id.in_(order_ids),
            Handover.status == "completed",
            Handover.actual_handover_end_time.is_not(None),
        ]
        handover_stmt = select(Handover).where(and_(*handover_conditions))
        handover_result = await db.execute(handover_stmt)
        handovers = list(handover_result.scalars().all())

        durations = [h.handover_duration_minutes for h in handovers if h.handover_duration_minutes]
        stats["total_handovers"] = len(handovers)
        stats["average_handover_time"] = (
            round(sum(durations) / len(durations), 2) if durations else 0.0
        )
        stats["handover_exceptions"] = len(
            [h for h in handovers if h.has_exception]
        )

        settlement_conditions = [
            Settlement.order_id.in_(order_ids),
            Settlement.created_at >= start_time,
            Settlement.created_at <= end_time,
        ]
        settlement_stmt = select(Settlement).where(and_(*settlement_conditions))
        settlement_result = await db.execute(settlement_stmt)
        settlements = list(settlement_result.scalars().all())

        stats["total_settlements"] = len(settlements)
        stats["total_settlement_amount"] = round(
            sum(s.final_amount or 0 for s in settlements), 2
        )
        stats["confirmed_settlements"] = len(
            [s for s in settlements if s.status == SettlementStatus.CONFIRMED.value]
        )
        stats["paid_settlements"] = len(
            [s for s in settlements if s.status == SettlementStatus.PAID.value]
        )
        stats["disputed_settlements"] = len(
            [s for s in settlements if s.status == SettlementStatus.DISPUTED.value]
        )
        stats["settlement_rate"] = (
            round((stats["confirmed_settlements"] + stats["paid_settlements"]) / len(settlements) * 100, 2)
            if settlements else 0.0
        )

        exception_conditions = [
            TransportException.order_id.in_(order_ids),
            TransportException.created_at >= start_time,
            TransportException.created_at <= end_time,
        ]
        exception_stmt = select(TransportException).where(and_(*exception_conditions))
        exception_result = await db.execute(exception_stmt)
        exceptions = list(exception_result.scalars().all())

        stats["total_exceptions"] = len(exceptions)
        stats["delay_exceptions"] = len(
            [e for e in exceptions if e.exception_type == "delay"]
        )
        stats["damage_exceptions"] = len(
            [e for e in exceptions if e.exception_type == "damage"]
        )
        stats["deviation_exceptions"] = len(
            [e for e in exceptions if e.exception_type == "deviation"]
        )

        return stats
