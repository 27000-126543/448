import uuid
import math
import random
from typing import List, Optional, Dict, Any, Tuple
from datetime import datetime, timedelta
from sqlalchemy import select, and_, or_, delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.transport import TransportPlan, TransportSegment, TransportResource, Station
from app.models.order import Order
from app.schemas.common import TransportMode, OrderStatus
from app.schemas.dispatch import (
    TransportPlanResponse,
    SegmentResponse,
    ScoreBreakdown,
    DispatchResult,
    ResourceAllocation,
)
from app.schemas.order import OrderStatusUpdate
from app.services.order_service import OrderService
from app.core.events import event_bus, EventMessage, EventType, EventRecipientType


MODE_SPEED = {
    TransportMode.ROAD: 60.0,
    TransportMode.RAIL: 80.0,
    TransportMode.WATER: 30.0,
    TransportMode.AIR: 600.0,
}

MODE_BASE_RATE = {
    TransportMode.ROAD: 3.5,
    TransportMode.RAIL: 1.8,
    TransportMode.WATER: 0.8,
    TransportMode.AIR: 12.0,
}

MODE_RELIABILITY = {
    TransportMode.ROAD: 85.0,
    TransportMode.RAIL: 92.0,
    TransportMode.WATER: 80.0,
    TransportMode.AIR: 95.0,
}

CITY_DISTANCE_CACHE: Dict[Tuple[str, str], float] = {}


def _generate_plan_no() -> str:
    now = datetime.now()
    prefix = "TP" + now.strftime("%Y%m%d%H%M%S")
    return prefix + uuid.uuid4().hex[:6].upper()


def _generate_segment_no() -> str:
    now = datetime.now()
    prefix = "TS" + now.strftime("%Y%m%d%H%M%S")
    return prefix + uuid.uuid4().hex[:6].upper()


class DispatchEngine:

    @staticmethod
    def estimate_distance_duration(
        origin_city: str,
        dest_city: str,
        mode: TransportMode,
    ) -> Tuple[float, float]:
        cache_key = (origin_city, dest_city)
        if cache_key in CITY_DISTANCE_CACHE:
            distance = CITY_DISTANCE_CACHE[cache_key]
        else:
            base_distance = random.uniform(200, 2500)
            distance = round(base_distance, 2)
            CITY_DISTANCE_CACHE[cache_key] = distance
            CITY_DISTANCE_CACHE[(dest_city, origin_city)] = distance

        speed = MODE_SPEED.get(mode, 50.0)
        duration_hours = round(distance / speed, 2)
        return distance, duration_hours

    @staticmethod
    async def select_optimal_resource(
        db: AsyncSession,
        mode: TransportMode,
        origin: str,
        destination: str,
        departure_time: datetime,
        weight: float,
        volume: float,
    ) -> Optional[TransportResource]:
        arrival_window_start = departure_time - timedelta(hours=12)
        arrival_window_end = departure_time + timedelta(hours=2)

        stmt = select(TransportResource).where(
            and_(
                TransportResource.mode == mode.value,
                TransportResource.status == "available",
                TransportResource.is_active == True,
                TransportResource.capacity_weight >= weight,
                TransportResource.capacity_volume >= volume,
                or_(
                    TransportResource.destination_location == origin,
                    TransportResource.current_location == origin,
                ),
                or_(
                    TransportResource.arrival_time.is_(None),
                    and_(
                        TransportResource.arrival_time >= arrival_window_start,
                        TransportResource.arrival_time <= arrival_window_end,
                    ),
                ),
            )
        ).order_by(
            TransportResource.reliability_score.desc(),
            TransportResource.utilization_rate.asc(),
            TransportResource.base_rate_per_km.asc(),
        )

        result = await db.execute(stmt)
        resources = list(result.scalars().all())

        if not resources:
            stmt = select(TransportResource).where(
                and_(
                    TransportResource.mode == mode.value,
                    TransportResource.status == "available",
                    TransportResource.is_active == True,
                    TransportResource.capacity_weight >= weight,
                    TransportResource.capacity_volume >= volume,
                )
            ).order_by(
                TransportResource.reliability_score.desc(),
                TransportResource.utilization_rate.asc(),
                TransportResource.base_rate_per_km.asc(),
            ).limit(10)
            result = await db.execute(stmt)
            resources = list(result.scalars().all())

        return resources[0] if resources else None

    @staticmethod
    def calculate_plan_score(
        plan_data: Dict[str, Any],
        order: Order,
    ) -> ScoreBreakdown:
        total_cost = plan_data.get("total_cost", 0)
        duration_hours = plan_data.get("estimated_duration_hours", 0)
        transit_count = plan_data.get("transit_count", 0)
        segments = plan_data.get("segments", [])

        cost_score = 100.0
        if order.cost_budget and order.cost_budget > 0:
            cost_ratio = total_cost / order.cost_budget
            if cost_ratio <= 0.8:
                cost_score = 100.0
            elif cost_ratio <= 1.0:
                cost_score = 100.0 - (cost_ratio - 0.8) * 250
            elif cost_ratio <= 1.2:
                cost_score = 50.0 - (cost_ratio - 1.0) * 200
            else:
                cost_score = max(0.0, 10.0 - (cost_ratio - 1.2) * 50)
        else:
            cost_score = max(0.0, min(100.0, 100.0 - (total_cost / 10000) * 10))

        time_score = 100.0
        if order.delivery_deadline and order.pickup_time:
            max_allowed_hours = (order.delivery_deadline - order.pickup_time).total_seconds() / 3600
            if max_allowed_hours > 0:
                time_ratio = duration_hours / max_allowed_hours
                if time_ratio <= 0.7:
                    time_score = 100.0
                elif time_ratio <= 0.9:
                    time_score = 100.0 - (time_ratio - 0.7) * 250
                elif time_ratio <= 1.0:
                    time_score = 50.0 - (time_ratio - 0.9) * 300
                else:
                    time_score = max(0.0, 20.0 - (time_ratio - 1.0) * 50)
        else:
            time_score = max(0.0, min(100.0, 100.0 - duration_hours / 10))

        reliability_score = 0.0
        if segments:
            for seg in segments:
                mode = seg.get("mode")
                if isinstance(mode, TransportMode):
                    mode_val = mode
                else:
                    mode_val = TransportMode(mode)
                seg_reliability = MODE_RELIABILITY.get(mode_val, 80.0)
                reliability_score += seg_reliability
            reliability_score = reliability_score / len(segments)

        transit_score = 100.0
        if transit_count == 0:
            transit_score = 100.0
        elif transit_count == 1:
            transit_score = 85.0
        elif transit_count == 2:
            transit_score = 65.0
        elif transit_count == 3:
            transit_score = 45.0
        else:
            transit_score = max(0.0, 45.0 - (transit_count - 3) * 15)

        sensitivity = order.time_sensitivity or "normal"
        if sensitivity == "urgent":
            cost_w, time_w, rel_w, transit_w = 0.20, 0.45, 0.20, 0.15
        elif sensitivity == "economy":
            cost_w, time_w, rel_w, transit_w = 0.45, 0.15, 0.20, 0.20
        else:
            cost_w, time_w, rel_w, transit_w = 0.30, 0.30, 0.20, 0.20

        overall_score = (
            cost_score * cost_w
            + time_score * time_w
            + reliability_score * rel_w
            + transit_score * transit_w
        )
        overall_score = round(overall_score, 2)

        return ScoreBreakdown(
            cost_score=round(cost_score, 2),
            time_score=round(time_score, 2),
            reliability_score=round(reliability_score, 2),
            transit_score=round(transit_score, 2),
            overall_score=overall_score,
        )

    @staticmethod
    def _generate_mode_combinations(
        origin_city: str,
        dest_city: str,
        time_sensitivity: str,
        weight: float,
        is_cross_border: bool,
    ) -> List[List[TransportMode]]:
        combinations = []

        if time_sensitivity == "urgent":
            combinations.append([TransportMode.AIR])
            combinations.append([TransportMode.ROAD, TransportMode.AIR, TransportMode.ROAD])
            combinations.append([TransportMode.AIR, TransportMode.ROAD])
            if weight > 500:
                combinations.append([TransportMode.ROAD, TransportMode.RAIL, TransportMode.ROAD])
            else:
                combinations.append([TransportMode.ROAD])
        elif time_sensitivity == "economy":
            if weight > 1000:
                combinations.append([TransportMode.ROAD, TransportMode.RAIL, TransportMode.ROAD])
                combinations.append([TransportMode.ROAD, TransportMode.WATER, TransportMode.ROAD])
                combinations.append([TransportMode.ROAD, TransportMode.RAIL])
            else:
                combinations.append([TransportMode.ROAD, TransportMode.RAIL, TransportMode.ROAD])
                combinations.append([TransportMode.ROAD])
                combinations.append([TransportMode.ROAD, TransportMode.WATER, TransportMode.ROAD])
                combinations.append([TransportMode.RAIL])
        else:
            combinations.append([TransportMode.ROAD])
            combinations.append([TransportMode.ROAD, TransportMode.RAIL, TransportMode.ROAD])
            combinations.append([TransportMode.ROAD, TransportMode.AIR, TransportMode.ROAD])
            if weight > 1000:
                combinations.append([TransportMode.ROAD, TransportMode.WATER, TransportMode.ROAD])
                combinations.append([TransportMode.RAIL])
            else:
                combinations.append([TransportMode.AIR, TransportMode.ROAD])
                combinations.append([TransportMode.ROAD, TransportMode.RAIL])

        unique_combinations = []
        seen = set()
        for combo in combinations:
            key = tuple(m.value for m in combo)
            if key not in seen:
                seen.add(key)
                unique_combinations.append(combo)

        return unique_combinations[:5]

    @staticmethod
    def _plan_mode_names(modes: List[TransportMode]) -> str:
        mode_names = {
            TransportMode.ROAD: "公路",
            TransportMode.RAIL: "铁路",
            TransportMode.WATER: "水路",
            TransportMode.AIR: "航空",
        }
        return "+".join(mode_names.get(m, m.value) for m in modes)

    @staticmethod
    def _get_transfer_city(origin: str, dest: str, mode: TransportMode) -> str:
        transfer_map = {
            (TransportMode.ROAD, TransportMode.RAIL): "铁路枢纽",
            (TransportMode.RAIL, TransportMode.ROAD): "铁路枢纽",
            (TransportMode.ROAD, TransportMode.AIR): "航空港",
            (TransportMode.AIR, TransportMode.ROAD): "航空港",
            (TransportMode.ROAD, TransportMode.WATER): "港口",
            (TransportMode.WATER, TransportMode.ROAD): "港口",
        }
        suffix = transfer_map.get((mode, mode), "中转站")
        return f"{origin}至{dest}{suffix}"

    @staticmethod
    async def generate_transport_plans(
        db: AsyncSession,
        order: Order,
    ) -> DispatchResult:
        pickup_time = order.pickup_time or datetime.utcnow()
        origin_city = order.origin_city
        dest_city = order.destination_city
        weight = order.weight
        volume = order.volume

        mode_combinations = DispatchEngine._generate_mode_combinations(
            origin_city=origin_city,
            dest_city=dest_city,
            time_sensitivity=order.time_sensitivity or "normal",
            weight=weight,
            is_cross_border=order.is_cross_border or False,
        )

        await db.execute(
            delete(TransportPlan).where(
                TransportPlan.order_id == order.id,
                TransportPlan.is_selected == False,
            )
        )

        plan_responses: List[TransportPlanResponse] = []
        plan_ids = []

        for combo_idx, mode_combo in enumerate(mode_combinations):
            plan_id = uuid.uuid4().hex
            plan_no = _generate_plan_no()

            segments_data = []
            total_distance = 0.0
            total_cost = 0.0
            total_duration = 0.0
            current_time = pickup_time
            current_city = origin_city
            transit_count = max(0, len(mode_combo) - 1)

            db_segments = []

            for seg_idx, mode in enumerate(mode_combo):
                is_last = seg_idx == len(mode_combo) - 1
                seg_origin = current_city
                seg_dest = dest_city if is_last else DispatchEngine._get_transfer_city(
                    current_city, dest_city, mode
                )

                distance, duration = DispatchEngine.estimate_distance_duration(
                    seg_origin, seg_dest, mode
                )

                customs_buffer = 0.0
                if order.is_cross_border and (seg_idx == 0 or is_last):
                    customs_buffer = 12.0

                departure_time = current_time
                arrival_time = current_time + timedelta(hours=duration + customs_buffer)

                base_rate = MODE_BASE_RATE.get(mode, 2.0)
                weight_cost = distance * weight * base_rate * 0.001
                volume_cost = distance * volume * base_rate * 0.0005
                segment_cost = round(weight_cost + volume_cost + base_rate * 50, 2)

                resource = await DispatchEngine.select_optimal_resource(
                    db=db,
                    mode=mode,
                    origin=seg_origin,
                    destination=seg_dest,
                    departure_time=departure_time,
                    weight=weight,
                    volume=volume,
                )

                resource_id = None
                resource_code = None
                carrier_id = None
                carrier_name = None
                resource_allocation = None

                if resource:
                    resource_id = resource.id
                    resource_code = resource.resource_code
                    carrier_id = resource.carrier_id
                    carrier_name = resource.carrier_name
                    resource_allocation = ResourceAllocation(
                        resource_id=resource.id,
                        resource_code=resource.resource_code,
                        mode=mode,
                        carrier_id=resource.carrier_id,
                        carrier_name=resource.carrier_name,
                        capacity_weight=resource.capacity_weight,
                        capacity_volume=resource.capacity_volume,
                        assigned_weight=weight,
                        assigned_volume=volume,
                        utilization_rate=(weight / resource.capacity_weight) * 100,
                        reliability_score=resource.reliability_score or 80.0,
                    )

                seg_id = uuid.uuid4().hex

                segment_resp = SegmentResponse(
                    id=seg_id,
                    segment_order=seg_idx + 1,
                    mode=mode,
                    origin_city=seg_origin,
                    origin_address=order.origin_address if seg_idx == 0 else None,
                    destination_city=seg_dest,
                    destination_address=order.destination_address if is_last else None,
                    resource_id=resource_id,
                    resource_code=resource_code,
                    carrier_id=carrier_id,
                    carrier_name=carrier_name,
                    planned_departure_time=departure_time,
                    planned_arrival_time=arrival_time,
                    distance_km=distance,
                    duration_hours=round(duration + customs_buffer, 2),
                    assigned_weight=weight,
                    assigned_volume=volume,
                    cost=segment_cost,
                    cost_breakdown={
                        "weight_cost": round(weight_cost, 2),
                        "volume_cost": round(volume_cost, 2),
                        "base_fee": round(base_rate * 50, 2),
                        "customs_fee": round(customs_buffer * 10, 2) if customs_buffer > 0 else 0,
                    },
                    resource_allocation=resource_allocation,
                )
                segments_data.append(segment_resp)

                db_segment = TransportSegment(
                    id=seg_id,
                    plan_id=plan_id,
                    order_id=order.id,
                    segment_order=seg_idx + 1,
                    mode=mode.value,
                    origin_city=seg_origin,
                    origin_address=order.origin_address if seg_idx == 0 else None,
                    origin_lat=order.origin_lat if seg_idx == 0 else None,
                    origin_lng=order.origin_lng if seg_idx == 0 else None,
                    destination_city=seg_dest,
                    destination_address=order.destination_address if is_last else None,
                    destination_lat=order.destination_lat if is_last else None,
                    destination_lng=order.destination_lng if is_last else None,
                    resource_id=resource_id,
                    resource_code=resource_code,
                    carrier_id=carrier_id,
                    carrier_name=carrier_name,
                    planned_departure_time=departure_time,
                    planned_arrival_time=arrival_time,
                    distance_km=distance,
                    duration_hours=round(duration + customs_buffer, 2),
                    assigned_weight=weight,
                    assigned_volume=volume,
                    cost=segment_cost,
                    cost_breakdown={
                        "weight_cost": round(weight_cost, 2),
                        "volume_cost": round(volume_cost, 2),
                        "base_fee": round(base_rate * 50, 2),
                        "customs_fee": round(customs_buffer * 10, 2) if customs_buffer > 0 else 0,
                    },
                    status="pending",
                )
                db_segments.append(db_segment)

                total_distance += distance
                total_cost += segment_cost
                total_duration += duration + customs_buffer
                current_time = arrival_time + timedelta(hours=2)
                current_city = seg_dest

            estimated_delivery = pickup_time + timedelta(hours=total_duration)
            mode_combo_str = DispatchEngine._plan_mode_names(mode_combo)

            plan_data_dict = {
                "total_cost": total_cost,
                "estimated_duration_hours": total_duration,
                "transit_count": transit_count,
                "segments": [{"mode": s.mode} for s in segments_data],
            }
            score = DispatchEngine.calculate_plan_score(plan_data_dict, order)

            plan = TransportPlanResponse(
                id=plan_id,
                plan_no=plan_no,
                order_id=order.id,
                plan_name=f"方案{combo_idx + 1}-{mode_combo_str}",
                total_distance=round(total_distance, 2),
                total_cost=round(total_cost, 2),
                estimated_duration_hours=round(total_duration, 2),
                estimated_delivery_time=estimated_delivery,
                mode_combinations=mode_combo_str,
                transit_count=transit_count,
                is_cross_border=order.is_cross_border or False,
                reliability_score=score.reliability_score,
                cost_score=score.cost_score,
                time_score=score.time_score,
                overall_score=score.overall_score,
                score=score,
                segments=segments_data,
            )
            plan_responses.append(plan)
            plan_ids.append(plan_id)

            db_plan = TransportPlan(
                id=plan_id,
                plan_no=plan_no,
                order_id=order.id,
                plan_name=plan.plan_name,
                total_distance=round(total_distance, 2),
                total_cost=round(total_cost, 2),
                estimated_duration_hours=round(total_duration, 2),
                estimated_delivery_time=estimated_delivery,
                mode_combinations=mode_combo_str,
                transit_count=transit_count,
                is_cross_border=order.is_cross_border or False,
                reliability_score=score.reliability_score,
                cost_score=score.cost_score,
                time_score=score.time_score,
                overall_score=score.overall_score,
                is_selected=False,
                is_active=True,
            )
            db.add(db_plan)
            for seg in db_segments:
                db.add(seg)

        plan_responses.sort(key=lambda p: p.overall_score, reverse=True)
        for idx, plan in enumerate(plan_responses):
            plan.rank = idx + 1

        plan_responses.sort(key=lambda p: p.rank)
        for idx, plan_resp in enumerate(plan_responses):
            stmt = select(TransportPlan).where(TransportPlan.id == plan_resp.id)
            result = await db.execute(stmt)
            db_plan = result.scalar_one_or_none()
            if db_plan:
                db_plan.rank = idx + 1

        recommended_plan_id = plan_responses[0].id if plan_responses else None

        await db.commit()

        await OrderService.update_status(db, order.id, OrderStatusUpdate(
            status=OrderStatus.PLANNING,
            reason="生成运输方案中",
        ))

        await event_bus.publish(EventMessage(
            event_type=EventType.DISPATCH_PLAN_GENERATED,
            order_id=order.id,
            data={
                "order_id": order.id,
                "order_no": order.order_no,
                "plans_count": len(plan_responses),
                "recommended_plan_id": recommended_plan_id,
            },
            recipients=[EventRecipientType.SHIPPER, EventRecipientType.DISPATCH_CENTER],
        ))

        return DispatchResult(
            order_id=order.id,
            order_no=order.order_no,
            plans_count=len(plan_responses),
            plans=plan_responses,
            recommended_plan_id=recommended_plan_id,
            notes=f"已生成{len(plan_responses)}个运输方案，按综合评分排序",
        )

    @staticmethod
    async def select_plan(
        db: AsyncSession,
        order: Order,
        plan_id: str,
    ) -> TransportPlan:
        stmt = select(TransportPlan).where(
            TransportPlan.id == plan_id,
            TransportPlan.order_id == order.id,
        )
        result = await db.execute(stmt)
        plan = result.scalar_one_or_none()
        if not plan:
            raise ValueError("运输方案不存在")

        await db.execute(
            TransportPlan.__table__.update()
            .where(TransportPlan.order_id == order.id)
            .values(is_selected=False)
        )

        plan.is_selected = True

        order.selected_plan_id = plan_id
        order.total_cost = plan.total_cost
        order.estimated_delivery_time = plan.estimated_delivery_time

        await OrderService.update_status(db, order.id, OrderStatusUpdate(
            status=OrderStatus.PLANNED,
            reason="已选定运输方案",
        ))

        await db.commit()
        await db.refresh(plan)
        await db.refresh(order)

        await event_bus.publish(EventMessage(
            event_type=EventType.RESOURCE_ASSIGNED,
            order_id=order.id,
            data={
                "order_id": order.id,
                "order_no": order.order_no,
                "plan_id": plan_id,
                "total_cost": plan.total_cost,
                "estimated_delivery_time": plan.estimated_delivery_time.isoformat() if plan.estimated_delivery_time else None,
            },
            recipients=[EventRecipientType.SHIPPER, EventRecipientType.CARRIER, EventRecipientType.DISPATCH_CENTER],
        ))

        return plan
