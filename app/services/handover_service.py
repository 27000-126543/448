import uuid
from typing import Optional, Dict, Any, Tuple
from datetime import datetime
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.handover import Handover
from app.models.work_order import WorkOrder
from app.models.order import Order
from app.models.transport import TransportSegment
from app.schemas.handover import HandoverCreate, HandoverVerifyRequest
from app.schemas.common import WorkOrderType, WorkOrderStatus
from app.core.exceptions import ValidationException, LogisticsException


def generate_handover_no() -> str:
    now = datetime.now()
    prefix = "HO" + now.strftime("%Y%m%d")
    return prefix + uuid.uuid4().hex[:8].upper()


def generate_work_order_no() -> str:
    now = datetime.now()
    prefix = "WO" + now.strftime("%Y%m%d")
    return prefix + uuid.uuid4().hex[:8].upper()


QUANTITY_DIFF_THRESHOLD = 0.05
WEIGHT_DIFF_THRESHOLD = 0.03
VOLUME_DIFF_THRESHOLD = 0.05


class HandoverService:

    @staticmethod
    async def create_handover(
        db: AsyncSession,
        order_id: str,
        from_segment_id: Optional[str],
        to_segment_id: Optional[str],
        station_data: Dict[str, Any],
    ) -> Handover:
        order_result = await db.execute(select(Order).where(Order.id == order_id))
        order = order_result.scalar_one_or_none()
        if not order:
            raise ValidationException(f"订单 {order_id} 不存在")

        from_segment = None
        to_segment = None
        from_mode = None
        to_mode = None
        expected_quantity = order.quantity
        expected_weight = order.weight
        expected_volume = order.volume

        if from_segment_id:
            from_seg_result = await db.execute(
                select(TransportSegment).where(TransportSegment.id == from_segment_id)
            )
            from_segment = from_seg_result.scalar_one_or_none()
            if from_segment:
                from_mode = from_segment.mode

        if to_segment_id:
            to_seg_result = await db.execute(
                select(TransportSegment).where(TransportSegment.id == to_segment_id)
            )
            to_segment = to_seg_result.scalar_one_or_none()
            if to_segment:
                to_mode = to_segment.mode

        handover = Handover(
            id=uuid.uuid4().hex,
            handover_order_no=generate_handover_no(),
            order_id=order_id,
            from_segment_id=from_segment_id,
            to_segment_id=to_segment_id,
            from_mode=from_mode,
            to_mode=to_mode,
            station_id=station_data.get("station_id"),
            station_name=station_data.get("station_name"),
            station_city=station_data.get("station_city"),
            planned_handover_time=station_data.get("planned_handover_time") or datetime.utcnow(),
            expected_quantity=expected_quantity,
            expected_weight=expected_weight,
            expected_volume=expected_volume,
            status="pending",
            documents=station_data.get("documents", []),
            remarks=station_data.get("remarks"),
            extra_data=station_data.get("extra_data", {}),
        )

        db.add(handover)
        await db.commit()
        await db.refresh(handover)

        return handover

    @staticmethod
    async def verify_handover_consistency(
        db: AsyncSession,
        handover_id: str,
        actual_data: HandoverVerifyRequest,
    ) -> Tuple[Handover, Optional[WorkOrder], Dict[str, Any]]:
        result = await db.execute(select(Handover).where(Handover.id == handover_id))
        handover = result.scalar_one_or_none()
        if not handover:
            raise ValidationException(f"交接单 {handover_id} 不存在")

        if handover.status in ("completed", "cancelled"):
            raise ValidationException(f"交接单 {handover_id} 已{handover.status}，无法再次校验")

        handover.actual_quantity = actual_data.actual_quantity
        handover.actual_weight = actual_data.actual_weight
        handover.actual_volume = actual_data.actual_volume
        handover.goods_condition = actual_data.goods_condition
        handover.actual_handover_start_time = datetime.utcnow()

        quantity_diff = 0.0
        weight_diff = 0.0
        volume_diff = 0.0
        quantity_diff_rate = 0.0
        weight_diff_rate = 0.0
        volume_diff_rate = 0.0

        if handover.expected_quantity and handover.expected_quantity > 0:
            quantity_diff = actual_data.actual_quantity - handover.expected_quantity
            quantity_diff_rate = abs(quantity_diff) / handover.expected_quantity

        if handover.expected_weight and handover.expected_weight > 0:
            weight_diff = actual_data.actual_weight - handover.expected_weight
            weight_diff_rate = abs(weight_diff) / handover.expected_weight

        if handover.expected_volume and handover.expected_volume > 0:
            volume_diff = actual_data.actual_volume - handover.expected_volume
            volume_diff_rate = abs(volume_diff) / handover.expected_volume

        handover.quantity_diff = quantity_diff
        handover.weight_diff = weight_diff
        handover.volume_diff = volume_diff

        has_exception = False
        exception_reasons = []

        if quantity_diff_rate > QUANTITY_DIFF_THRESHOLD:
            has_exception = True
            exception_reasons.append(
                f"数量差异 {quantity_diff_rate * 100:.2f}% 超过阈值 {QUANTITY_DIFF_THRESHOLD * 100}%"
            )

        if weight_diff_rate > WEIGHT_DIFF_THRESHOLD:
            has_exception = True
            exception_reasons.append(
                f"重量差异 {weight_diff_rate * 100:.2f}% 超过阈值 {WEIGHT_DIFF_THRESHOLD * 100}%"
            )

        if volume_diff_rate > VOLUME_DIFF_THRESHOLD:
            has_exception = True
            exception_reasons.append(
                f"体积差异 {volume_diff_rate * 100:.2f}% 超过阈值 {VOLUME_DIFF_THRESHOLD * 100}%"
            )

        if actual_data.goods_condition and actual_data.goods_condition != "normal":
            has_exception = True
            exception_reasons.append(f"货物状态异常: {actual_data.goods_condition}")

        work_order = None
        if has_exception:
            handover.has_exception = True
            handover.status = "exception"
            exception_desc = "; ".join(exception_reasons)
            handover.exception_description = exception_desc

            work_order = WorkOrder(
                id=uuid.uuid4().hex,
                work_order_no=generate_work_order_no(),
                order_id=handover.order_id,
                handover_id=handover.id,
                work_order_type=WorkOrderType.HANDOVER_EXCEPTION.value,
                priority=7,
                risk_level="high" if weight_diff_rate > WEIGHT_DIFF_THRESHOLD else "medium",
                title=f"交接单{handover.handover_order_no}货物异常",
                description=exception_desc,
                origin_station=handover.station_name,
                origin_city=handover.station_city,
                assigned_station_name=handover.station_name,
                status=WorkOrderStatus.PENDING.value,
                exception_details={
                    "quantity_diff": quantity_diff,
                    "weight_diff": weight_diff,
                    "volume_diff": volume_diff,
                    "quantity_diff_rate": round(quantity_diff_rate, 4),
                    "weight_diff_rate": round(weight_diff_rate, 4),
                    "volume_diff_rate": round(volume_diff_rate, 4),
                    "goods_condition": actual_data.goods_condition,
                    "expected_quantity": handover.expected_quantity,
                    "expected_weight": handover.expected_weight,
                    "expected_volume": handover.expected_volume,
                    "actual_quantity": actual_data.actual_quantity,
                    "actual_weight": actual_data.actual_weight,
                    "actual_volume": actual_data.actual_volume,
                },
                creator_name=actual_data.operator_name or "system",
            )
            db.add(work_order)

            from app.models.exception import TransportException

            exception_no = "EX" + datetime.now().strftime("%Y%m%d%H%M%S") + uuid.uuid4().hex[:4].upper()
            handover_exception = TransportException(
                id=uuid.uuid4().hex,
                exception_no=exception_no,
                order_id=handover.order_id,
                segment_id=handover.to_segment_id or handover.from_segment_id,
                exception_type="handover_mismatch",
                severity="high" if weight_diff_rate > WEIGHT_DIFF_THRESHOLD else "medium",
                title=f"交接单{handover.handover_order_no}货物交接异常",
                description=exception_desc,
                current_location=handover.station_name,
                affected_quantity=abs(quantity_diff),
                affected_weight=abs(weight_diff),
                detection_method="handover_verify",
                status="pending",
                has_reassignment=False,
                reporter_name=actual_data.operator_name or "system",
                reported_time=datetime.utcnow(),
                extra_data={
                    "handover_id": handover.id,
                    "handover_order_no": handover.handover_order_no,
                    "work_order_id": work_order.id if work_order else None,
                    "work_order_no": work_order.work_order_no if work_order else None,
                    "quantity_diff": quantity_diff,
                    "weight_diff": weight_diff,
                    "volume_diff": volume_diff,
                    "quantity_diff_rate": round(quantity_diff_rate, 4),
                    "weight_diff_rate": round(weight_diff_rate, 4),
                    "volume_diff_rate": round(volume_diff_rate, 4),
                    "goods_condition": actual_data.goods_condition,
                    "expected": {
                        "quantity": handover.expected_quantity,
                        "weight": handover.expected_weight,
                        "volume": handover.expected_volume,
                    },
                    "actual": {
                        "quantity": actual_data.actual_quantity,
                        "weight": actual_data.actual_weight,
                        "volume": actual_data.actual_volume,
                    },
                    "station": {
                        "id": handover.station_id,
                        "name": handover.station_name,
                        "city": handover.station_city,
                    },
                },
            )
            db.add(handover_exception)

            if work_order:
                extra = work_order.exception_details if work_order.exception_details else {}
                if isinstance(extra, dict):
                    extra["transport_exception_id"] = handover_exception.id
                    extra["transport_exception_no"] = handover_exception.exception_no
                    work_order.exception_details = extra
        else:
            handover.status = "verified"

        if actual_data.photos:
            handover.photos = actual_data.photos
        if actual_data.remarks:
            handover.remarks = (handover.remarks or "") + ("\n" if handover.remarks else "") + actual_data.remarks

        await db.commit()
        await db.refresh(handover)
        if work_order:
            await db.refresh(work_order)

        verify_result = {
            "has_exception": has_exception,
            "quantity_diff": quantity_diff,
            "weight_diff": weight_diff,
            "volume_diff": volume_diff,
            "quantity_diff_rate": round(quantity_diff_rate, 4),
            "weight_diff_rate": round(weight_diff_rate, 4),
            "volume_diff_rate": round(volume_diff_rate, 4),
            "exception_reasons": exception_reasons,
        }

        return handover, work_order, verify_result

    @staticmethod
    async def handle_handover_exception(
        db: AsyncSession,
        handover_id: str,
        exception_data: Dict[str, Any],
    ) -> Handover:
        result = await db.execute(select(Handover).where(Handover.id == handover_id))
        handover = result.scalar_one_or_none()
        if not handover:
            raise ValidationException(f"交接单 {handover_id} 不存在")

        if not handover.has_exception:
            raise ValidationException(f"交接单 {handover_id} 无异常需要处理")

        resolution_notes = exception_data.get("resolution_notes")
        resolution_actions = exception_data.get("resolution_actions", [])
        operator_name = exception_data.get("operator_name", "system")

        if exception_data.get("actual_quantity") is not None:
            handover.actual_quantity = exception_data["actual_quantity"]
        if exception_data.get("actual_weight") is not None:
            handover.actual_weight = exception_data["actual_weight"]
        if exception_data.get("actual_volume") is not None:
            handover.actual_volume = exception_data["actual_volume"]

        if resolution_notes:
            handover.remarks = (handover.remarks or "") + (
                f"\n[{operator_name} 异常处理]: {resolution_notes}"
            )

        if handover.extra_data:
            extra = dict(handover.extra_data)
        else:
            extra = {}
        extra["exception_resolution"] = {
            "resolution_notes": resolution_notes,
            "resolution_actions": resolution_actions,
            "handled_by": operator_name,
            "handled_at": datetime.utcnow().isoformat(),
        }
        handover.extra_data = extra

        if exception_data.get("mark_resolved", True):
            handover.has_exception = False
            handover.status = "verified"

        await db.commit()
        await db.refresh(handover)

        return handover

    @staticmethod
    async def complete_handover(
        db: AsyncSession,
        handover_id: str,
        operator_data: Dict[str, Any],
    ) -> Handover:
        result = await db.execute(select(Handover).where(Handover.id == handover_id))
        handover = result.scalar_one_or_none()
        if not handover:
            raise ValidationException(f"交接单 {handover_id} 不存在")

        if handover.status == "completed":
            return handover

        if handover.status == "cancelled":
            raise LogisticsException(
                f"交接单已取消，无法完成。当前状态: cancelled，请重新创建交接单",
                code=409,
            )

        if handover.has_exception:
            raise LogisticsException(
                f"交接单存在未处理异常，无法完成交接。"
                f"异常原因: {handover.exception_description or '请查看异常详情'}。"
                f"请先调用 /api/v1/handover/{handover_id}/exception 处理异常后再继续，"
                f"或在异常管理中处理关联异常记录后重试。",
                code=409,
            )

        if handover.status == "exception" and not handover.has_exception:
            pass

        if handover.status not in ("verified", "pending", "exception"):
            raise LogisticsException(
                f"交接单当前状态为 {handover.status}，无法完成交接。"
                f"需要先调用 /api/v1/handover/{handover_id}/verify 完成货物校验步骤，"
                f"然后才能调用完成交接接口。",
                code=409,
            )

        if handover.status == "pending":
            pass

        now = datetime.utcnow()
        handover.actual_handover_end_time = now
        handover.operator_from = operator_data.get("operator_from", handover.operator_from)
        handover.operator_to = operator_data.get("operator_to", handover.operator_to)

        if not handover.actual_handover_start_time:
            handover.actual_handover_start_time = now

        if handover.actual_handover_start_time and handover.actual_handover_end_time:
            duration = (
                handover.actual_handover_end_time - handover.actual_handover_start_time
            ).total_seconds() / 60.0
            handover.handover_duration_minutes = round(duration, 2)

        signatures = operator_data.get("signatures")
        if signatures:
            handover.signatures = signatures

        if operator_data.get("remarks"):
            handover.remarks = (handover.remarks or "") + (
                "\n" if handover.remarks else ""
            ) + f"[完成交接]: {operator_data['remarks']}"

        handover.status = "completed"

        await db.commit()
        await db.refresh(handover)

        return handover
