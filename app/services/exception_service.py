import uuid
import math
from typing import Optional, List, Dict, Any, Tuple
from datetime import datetime, timedelta
from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.exception import TransportException, Notification
from app.models.work_order import WorkOrder, ReassignmentProposal
from app.models.transport import TransportSegment, Station
from app.models.order import Order
from app.schemas.exception import (
    TransportExceptionCreate,
    WorkOrderCreate,
    ReassignmentProposalCreate,
)
from app.schemas.common import OrderStatus, WorkOrderStatus, WorkOrderType
from app.core.exceptions import ValidationException
from app.core.events import event_bus, EventMessage, EventType, EventRecipientType


def generate_exception_no() -> str:
    now = datetime.now()
    prefix = "EXC" + now.strftime("%Y%m%d")
    return prefix + uuid.uuid4().hex[:8].upper()


def generate_work_order_no() -> str:
    now = datetime.now()
    prefix = "WO" + now.strftime("%Y%m%d")
    return prefix + uuid.uuid4().hex[:8].upper()


def generate_reassignment_no() -> str:
    now = datetime.now()
    prefix = "REA" + now.strftime("%Y%m%d")
    return prefix + uuid.uuid4().hex[:8].upper()


def _haversine_distance(
    lat1: float, lng1: float, lat2: float, lng2: float
) -> float:
    R = 6371.0
    lat1_rad = math.radians(lat1)
    lat2_rad = math.radians(lat2)
    dlat = math.radians(lat2 - lat1)
    dlng = math.radians(lng2 - lng1)

    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(lat1_rad) * math.cos(lat2_rad) * math.sin(dlng / 2) ** 2
    )
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return R * c


class ExceptionService:

    @staticmethod
    async def detect_delay_exception(
        db: AsyncSession,
        segment_id: str,
        delay_minutes: float,
    ) -> Optional[TransportException]:
        stmt = select(TransportSegment).where(TransportSegment.id == segment_id)
        result = await db.execute(stmt)
        segment = result.scalar_one_or_none()

        if not segment:
            raise ValidationException(f"运输段 {segment_id} 不存在")

        if delay_minutes < 30:
            return None

        severity = "low"
        if delay_minutes >= 120:
            severity = "high"
        elif delay_minutes >= 60:
            severity = "medium"

        exception_data = TransportExceptionCreate(
            order_id=segment.order_id,
            segment_id=segment.id,
            exception_type="delay",
            severity=severity,
            title=f"运输延误 {int(delay_minutes)} 分钟",
            description=f"运输段 {segment.segment_order} 预计延误 {delay_minutes} 分钟，运输方式: {segment.mode}",
            delay_minutes=delay_minutes,
            detection_method="auto",
            source_data={
                "segment_id": segment_id,
                "planned_arrival": segment.planned_arrival_time.isoformat() if segment.planned_arrival_time else None,
                "delay_minutes": delay_minutes,
            },
        )

        exception = await ExceptionService.create_exception(db, exception_data)

        order_stmt = select(Order).where(Order.id == segment.order_id)
        order_result = await db.execute(order_stmt)
        order = order_result.scalar_one_or_none()
        if order and order.status != OrderStatus.EXCEPTION.value:
            order.status = OrderStatus.EXCEPTION.value

        await db.commit()

        await event_bus.publish(EventMessage(
            event_type=EventType.TRANSPORT_DELAY,
            order_id=segment.order_id,
            data={
                "exception_id": exception.id,
                "segment_id": segment_id,
                "delay_minutes": delay_minutes,
                "severity": severity,
            },
            recipients=[
                EventRecipientType.SHIPPER,
                EventRecipientType.CARRIER,
                EventRecipientType.DISPATCH_CENTER,
            ],
        ))

        return exception

    @staticmethod
    async def detect_damage_exception(
        db: AsyncSession,
        order_id: str,
        segment_id: str,
        damage_data: Dict[str, Any],
    ) -> TransportException:
        order_stmt = select(Order).where(Order.id == order_id)
        order_result = await db.execute(order_stmt)
        order = order_result.scalar_one_or_none()

        if not order:
            raise ValidationException(f"订单 {order_id} 不存在")

        damage_extent = damage_data.get("extent", "minor")
        damage_value = damage_data.get("value", 0.0)
        affected_quantity = damage_data.get("quantity", 0.0)
        affected_weight = damage_data.get("weight", 0.0)
        description = damage_data.get("description", "")

        severity = "low"
        if damage_extent == "severe" or (damage_value and damage_value > 10000):
            severity = "high"
        elif damage_extent == "moderate" or (damage_value and damage_value > 1000):
            severity = "medium"

        exception_data = TransportExceptionCreate(
            order_id=order_id,
            segment_id=segment_id,
            exception_type="damage",
            severity=severity,
            title=f"货物损坏 - {damage_extent}",
            description=description or f"货物在运输过程中发生损坏，损坏程度: {damage_extent}",
            damage_extent=damage_extent,
            damage_value=damage_value,
            affected_quantity=affected_quantity,
            affected_weight=affected_weight,
            detection_method="manual",
            source_data=damage_data,
        )

        exception = await ExceptionService.create_exception(db, exception_data)

        if order.status != OrderStatus.EXCEPTION.value:
            order.status = OrderStatus.EXCEPTION.value

        await db.commit()

        await event_bus.publish(EventMessage(
            event_type=EventType.TRANSPORT_DAMAGE,
            order_id=order_id,
            data={
                "exception_id": exception.id,
                "segment_id": segment_id,
                "damage_extent": damage_extent,
                "damage_value": damage_value,
                "severity": severity,
            },
            recipients=[
                EventRecipientType.SHIPPER,
                EventRecipientType.CARRIER,
                EventRecipientType.DISPATCH_CENTER,
                EventRecipientType.STATION_STAFF,
            ],
        ))

        return exception

    @staticmethod
    async def detect_deviation_exception(
        db: AsyncSession,
        segment_id: str,
        current_lat: float,
        current_lng: float,
        planned_route: Optional[List[Dict[str, float]]] = None,
    ) -> Optional[TransportException]:
        stmt = select(TransportSegment).where(TransportSegment.id == segment_id)
        result = await db.execute(stmt)
        segment = result.scalar_one_or_none()

        if not segment:
            raise ValidationException(f"运输段 {segment_id} 不存在")

        deviation_distance_km = 0.0
        if planned_route and len(planned_route) >= 2:
            min_distance = float("inf")
            for i in range(len(planned_route) - 1):
                p1 = planned_route[i]
                p2 = planned_route[i + 1]
                d1 = _haversine_distance(
                    current_lat, current_lng, p1.get("lat", 0), p1.get("lng", 0)
                )
                d2 = _haversine_distance(
                    current_lat, current_lng, p2.get("lat", 0), p2.get("lng", 0)
                )
                min_distance = min(min_distance, d1, d2)
            deviation_distance_km = min_distance
        else:
            if segment.origin_lat and segment.origin_lng:
                d_origin = _haversine_distance(
                    current_lat, current_lng, segment.origin_lat, segment.origin_lng
                )
            else:
                d_origin = float("inf")
            if segment.destination_lat and segment.destination_lng:
                d_dest = _haversine_distance(
                    current_lat,
                    current_lng,
                    segment.destination_lat,
                    segment.destination_lng,
                )
            else:
                d_dest = float("inf")
            deviation_distance_km = min(d_origin, d_dest) * 0.3

        if deviation_distance_km < 5.0:
            return None

        severity = "low"
        if deviation_distance_km >= 50:
            severity = "high"
        elif deviation_distance_km >= 20:
            severity = "medium"

        exception_data = TransportExceptionCreate(
            order_id=segment.order_id,
            segment_id=segment.id,
            exception_type="deviation",
            severity=severity,
            title=f"线路偏离 {round(deviation_distance_km, 1)} 公里",
            description=f"运输车辆偏离规划路线约 {round(deviation_distance_km, 1)} 公里",
            current_lat=current_lat,
            current_lng=current_lng,
            deviation_distance_km=round(deviation_distance_km, 2),
            detection_method="auto",
            source_data={
                "current_lat": current_lat,
                "current_lng": current_lng,
                "deviation_distance_km": deviation_distance_km,
            },
        )

        exception = await ExceptionService.create_exception(db, exception_data)

        order_stmt = select(Order).where(Order.id == segment.order_id)
        order_result = await db.execute(order_stmt)
        order = order_result.scalar_one_or_none()
        if order and order.status != OrderStatus.EXCEPTION.value:
            order.status = OrderStatus.EXCEPTION.value

        await db.commit()

        await event_bus.publish(EventMessage(
            event_type=EventType.TRANSPORT_DEVIATION,
            order_id=segment.order_id,
            data={
                "exception_id": exception.id,
                "segment_id": segment_id,
                "deviation_distance_km": deviation_distance_km,
                "current_lat": current_lat,
                "current_lng": current_lng,
                "severity": severity,
            },
            recipients=[
                EventRecipientType.CARRIER,
                EventRecipientType.DISPATCH_CENTER,
                EventRecipientType.STATION_STAFF,
            ],
        ))

        return exception

    @staticmethod
    async def create_exception(
        db: AsyncSession,
        exception_data: TransportExceptionCreate,
    ) -> TransportException:
        exception = TransportException(
            id=uuid.uuid4().hex,
            exception_no=generate_exception_no(),
            status="pending",
            reported_time=datetime.utcnow(),
            **exception_data.model_dump(exclude_none=True),
        )
        db.add(exception)
        await db.commit()
        await db.refresh(exception)
        return exception

    @staticmethod
    async def generate_reassignment_proposal(
        db: AsyncSession,
        order_id: str,
        exception: TransportException,
    ) -> ReassignmentProposal:
        order_stmt = select(Order).where(Order.id == order_id)
        order_result = await db.execute(order_stmt)
        order = order_result.scalar_one_or_none()

        if not order:
            raise ValidationException(f"订单 {order_id} 不存在")

        segments_stmt = select(TransportSegment).where(
            TransportSegment.order_id == order_id
        ).order_by(TransportSegment.segment_order)
        seg_result = await db.execute(segments_stmt)
        segments = list(seg_result.scalars().all())

        original_plan: Dict[str, Any] = {}
        if segments:
            original_plan = {
                "segments": [
                    {
                        "id": s.id,
                        "segment_order": s.segment_order,
                        "mode": s.mode,
                        "origin_city": s.origin_city,
                        "destination_city": s.destination_city,
                        "resource_id": s.resource_id,
                        "resource_code": s.resource_code,
                    }
                    for s in segments
                ],
                "total_cost": order.total_cost,
                "estimated_delivery_time": order.estimated_delivery_time.isoformat()
                if order.estimated_delivery_time
                else None,
            }

        proposed_plans: List[Dict[str, Any]] = []
        base_delay = exception.delay_minutes or 0

        plan1 = {
            "plan_name": "加急改派方案",
            "description": "更换为更快的运输资源，尽可能减少延误影响",
            "estimated_delay_minutes": max(0, base_delay - 60),
            "additional_cost": round((order.total_cost or 0) * 0.15, 2),
            "priority": "urgent",
            "mode_adjustment": "upgrade",
        }
        proposed_plans.append(plan1)

        plan2 = {
            "plan_name": "标准改派方案",
            "description": "更换可用运输资源，保持成本基本不变",
            "estimated_delay_minutes": base_delay,
            "additional_cost": round((order.total_cost or 0) * 0.05, 2),
            "priority": "normal",
            "mode_adjustment": "same",
        }
        proposed_plans.append(plan2)

        plan3 = {
            "plan_name": "经济改派方案",
            "description": "选择经济方案，可能延长运输时间但降低额外成本",
            "estimated_delay_minutes": base_delay + 120,
            "additional_cost": 0.0,
            "priority": "economy",
            "mode_adjustment": "downgrade",
        }
        proposed_plans.append(plan3)

        proposal_data = ReassignmentProposalCreate(
            order_id=order_id,
            original_segment_id=exception.segment_id,
            exception_id=exception.id,
            exception_type=exception.exception_type,
            exception_description=exception.description,
            original_plan=original_plan,
            proposed_plans=proposed_plans,
            recommended_plan_index=0,
            shipper_id=order.shipper_id,
            shipper_name=order.shipper_name,
        )

        proposal = ReassignmentProposal(
            id=uuid.uuid4().hex,
            status="pending",
            **proposal_data.model_dump(exclude_none=True),
        )
        db.add(proposal)

        exception.has_reassignment = True
        exception.reassignment_id = proposal.id

        await db.commit()
        await db.refresh(proposal)
        await db.refresh(exception)

        await event_bus.publish(EventMessage(
            event_type=EventType.REASSIGNMENT_PROPOSED,
            order_id=order_id,
            data={
                "proposal_id": proposal.id,
                "exception_id": exception.id,
                "exception_type": exception.exception_type,
                "plans_count": len(proposed_plans),
                "recommended_index": 0,
            },
            recipients=[EventRecipientType.SHIPPER, EventRecipientType.DISPATCH_CENTER],
        ))

        return proposal

    @staticmethod
    async def confirm_reassignment(
        db: AsyncSession,
        proposal_id: str,
        plan_index: int,
        confirmer_id: Optional[int] = None,
    ) -> ReassignmentProposal:
        stmt = select(ReassignmentProposal).where(ReassignmentProposal.id == proposal_id)
        result = await db.execute(stmt)
        proposal = result.scalar_one_or_none()

        if not proposal:
            raise ValidationException(f"改派方案 {proposal_id} 不存在")

        if proposal.status != "pending":
            raise ValidationException(f"改派方案状态为 {proposal.status}，无法确认")

        proposed_plans = proposal.proposed_plans or []
        if plan_index < 0 or plan_index >= len(proposed_plans):
            raise ValidationException(f"方案索引 {plan_index} 超出范围")

        proposal.status = "confirmed"
        proposal.confirmed_plan_index = plan_index
        proposal.confirmed_at = datetime.utcnow()
        proposal.confirmed_by = confirmer_id

        exc_stmt = select(TransportException).where(
            TransportException.id == proposal.exception_id
        )
        exc_result = await db.execute(exc_stmt)
        exception = exc_result.scalar_one_or_none()
        if exception:
            exception.status = "resolved"
            exception.resolved_at = datetime.utcnow()
            exception.resolution_method = "reassignment"
            selected_plan = proposed_plans[plan_index] if proposed_plans else {}
            exception.resolution_notes = f"已确认改派方案: {selected_plan.get('plan_name', '')}"

        await db.commit()
        await db.refresh(proposal)

        await event_bus.publish(EventMessage(
            event_type=EventType.REASSIGNMENT_CONFIRMED,
            order_id=proposal.order_id,
            data={
                "proposal_id": proposal.id,
                "confirmed_plan_index": plan_index,
                "confirmed_plan": proposed_plans[plan_index] if proposed_plans else {},
                "confirmed_at": proposal.confirmed_at.isoformat() if proposal.confirmed_at else None,
            },
            recipients=[
                EventRecipientType.SHIPPER,
                EventRecipientType.CARRIER,
                EventRecipientType.DISPATCH_CENTER,
            ],
        ))

        return proposal

    @staticmethod
    async def create_work_order(
        db: AsyncSession,
        work_order_data: WorkOrderCreate,
    ) -> WorkOrder:
        work_order = WorkOrder(
            id=uuid.uuid4().hex,
            work_order_no=generate_work_order_no(),
            status=WorkOrderStatus.PENDING.value,
            **work_order_data.model_dump(exclude_none=True),
        )
        db.add(work_order)
        await db.commit()
        await db.refresh(work_order)
        return work_order

    @staticmethod
    async def assign_work_order_to_nearest(
        db: AsyncSession,
        work_order_id: str,
        city: str,
    ) -> WorkOrder:
        stmt = select(WorkOrder).where(WorkOrder.id == work_order_id)
        result = await db.execute(stmt)
        work_order = result.scalar_one_or_none()

        if not work_order:
            raise ValidationException(f"工单 {work_order_id} 不存在")

        station_stmt = select(Station).where(
            and_(
                Station.city == city,
                Station.is_active == True,
            )
        ).order_by(Station.id)
        station_result = await db.execute(station_stmt)
        stations = list(station_result.scalars().all())

        if not stations:
            station_stmt_all = select(Station).where(Station.is_active == True).order_by(Station.id).limit(5)
            station_result_all = await db.execute(station_stmt_all)
            stations = list(station_result_all.scalars().all())

        if stations:
            assigned_station = stations[0]
            work_order.assigned_station_id = assigned_station.id
            work_order.assigned_station_name = assigned_station.name
            work_order.origin_city = assigned_station.city
            work_order.status = WorkOrderStatus.ASSIGNED.value

        await db.commit()
        await db.refresh(work_order)
        return work_order
