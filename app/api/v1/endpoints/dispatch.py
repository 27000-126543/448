from typing import Optional, List
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.database import get_db
from app.schemas.common import APIResponse, success_response
from app.services.order_service import OrderService
from app.services.dispatch_engine import DispatchEngine
from app.services.conflict_resolver import ConflictResolver
from app.models.transport import TransportPlan, TransportSegment
from app.schemas.dispatch import TransportPlanResponse, SegmentResponse
from app.schemas.common import TransportMode

router = APIRouter(tags=["智能调度"])


def _segment_to_response(seg):
    return SegmentResponse(
        id=seg.id,
        segment_order=seg.segment_order,
        mode=TransportMode(seg.mode) if seg.mode else TransportMode.ROAD,
        origin_station_id=seg.origin_station_id,
        origin_station_name=seg.origin_station_name,
        origin_city=seg.origin_city or "",
        origin_address=seg.origin_address,
        destination_station_id=seg.destination_station_id,
        destination_station_name=seg.destination_station_name,
        destination_city=seg.destination_city or "",
        destination_address=seg.destination_address,
        resource_id=seg.resource_id,
        resource_code=seg.resource_code,
        carrier_id=seg.carrier_id,
        carrier_name=seg.carrier_name,
        planned_departure_time=seg.planned_departure_time,
        planned_arrival_time=seg.planned_arrival_time,
        distance_km=seg.distance_km,
        duration_hours=seg.duration_hours or 0,
        assigned_weight=seg.assigned_weight or 0,
        assigned_volume=seg.assigned_volume or 0,
        cost=seg.cost or 0,
        cost_breakdown=seg.cost_breakdown,
        status=seg.status,
        extra_data=seg.extra_data if isinstance(seg.extra_data, dict) else dict(seg.extra_data) if seg.extra_data else None,
    )


@router.post("/orders/{order_id}/plans", response_model=APIResponse)
async def generate_transport_plans(
    order_id: str,
    db: AsyncSession = Depends(get_db),
):
    order = await OrderService.get_order(db, order_id)
    result = await DispatchEngine.generate_transport_plans(db, order)
    return success_response(result, "联运方案生成成功")


@router.get("/orders/{order_id}/plans", response_model=APIResponse)
async def get_order_transport_plans(
    order_id: str,
    db: AsyncSession = Depends(get_db),
):
    stmt = (
        select(TransportPlan)
        .where(TransportPlan.order_id == order_id, TransportPlan.is_active == True)
        .order_by(TransportPlan.rank.asc().nullslast(), TransportPlan.created_at.desc())
    )
    result = await db.execute(stmt)
    plans = list(result.scalars().all())

    plan_responses = []
    for plan in plans:
        seg_stmt = (
            select(TransportSegment)
            .where(TransportSegment.plan_id == plan.id)
            .order_by(TransportSegment.segment_order.asc())
        )
        seg_result = await db.execute(seg_stmt)
        segments = list(seg_result.scalars().all())

        segment_responses = [
            _segment_to_response(seg) for seg in segments
        ]

        plan_resp = TransportPlanResponse(
            id=plan.id,
            plan_no=getattr(plan, "plan_no", None),
            order_id=plan.order_id,
            plan_name=plan.plan_name,
            total_distance=plan.total_distance,
            total_cost=plan.total_cost,
            estimated_duration_hours=plan.estimated_duration_hours,
            estimated_delivery_time=plan.estimated_delivery_time,
            mode_combinations=plan.mode_combinations,
            transit_count=plan.transit_count,
            is_cross_border=plan.is_cross_border,
            reliability_score=plan.reliability_score or 0,
            cost_score=plan.cost_score or 0,
            time_score=plan.time_score or 0,
            overall_score=plan.overall_score or 0,
            rank=plan.rank,
            is_selected=plan.is_selected,
            segments=segment_responses,
            created_at=plan.created_at,
        )
        plan_responses.append(plan_resp)

    data = {
        "items": plan_responses,
        "total": len(plan_responses),
        "order_id": order_id,
    }
    return success_response(data)


@router.post("/orders/{order_id}/plans/{plan_id}/select", response_model=APIResponse)
async def select_transport_plan(
    order_id: str,
    plan_id: str,
    db: AsyncSession = Depends(get_db),
):
    order = await OrderService.get_order(db, order_id)
    plan = await DispatchEngine.select_plan(db, order, plan_id)
    return success_response({
        "plan_id": plan.id,
        "plan_no": plan.plan_no,
        "plan_name": plan.plan_name,
        "total_cost": plan.total_cost,
        "estimated_delivery_time": plan.estimated_delivery_time.isoformat() if plan.estimated_delivery_time else None,
        "order_status": order.status,
        "rank": plan.rank,
        "overall_score": plan.overall_score,
    }, "方案已选定")


@router.get("/resources", response_model=APIResponse)
async def list_transport_resources(
    mode: Optional[str] = None,
    status: Optional[str] = None,
    city: Optional[str] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    from sqlalchemy import func, and_
    from app.models.transport import TransportResource

    stmt = select(TransportResource)
    conditions = []
    if mode:
        conditions.append(TransportResource.mode == mode)
    if status:
        conditions.append(TransportResource.status == status)
    if city:
        conditions.append(TransportResource.current_location.contains(city))
    if conditions:
        stmt = stmt.where(and_(*conditions))

    count_stmt = select(func.count()).select_from(stmt.subquery())
    total = (await db.execute(count_stmt)).scalar()

    stmt = stmt.order_by(TransportResource.last_update_time.desc())
    stmt = stmt.offset((page - 1) * page_size).limit(page_size)
    result = await db.execute(stmt)
    resources = list(result.scalars().all())

    return success_response({
        "items": resources,
        "total": total,
        "page": page,
        "page_size": page_size,
    })


@router.post("/conflicts/check", response_model=APIResponse)
async def check_schedule_conflicts(
    plan_id: str,
    db: AsyncSession = Depends(get_db),
):
    plan_stmt = (
        select(TransportPlan).where(TransportPlan.id == plan_id)
    )
    plan_result = await db.execute(plan_stmt)
    plan = plan_result.scalar_one_or_none()
    if not plan:
        return APIResponse(code=404, message="运输方案不存在")

    seg_stmt = (
        select(TransportSegment)
        .where(TransportSegment.plan_id == plan_id)
        .order_by(TransportSegment.segment_order.asc())
    )
    result = await db.execute(seg_stmt)
    segments = list(result.scalars().all())

    segment_responses = [_segment_to_response(seg) for seg in segments]
    all_conflicts = []
    for seg in segments:
        if seg.resource_id:
            seg_conflicts = await ConflictResolver.check_resource_conflict(
                db=db,
                resource_id=seg.resource_id,
                start_time=seg.planned_departure_time,
                end_time=seg.planned_arrival_time,
                exclude_segment_id=seg.id,
                exclude_plan_id=plan_id,
            )
            all_conflicts.extend(seg_conflicts)

    return success_response({
        "plan_id": plan_id,
        "has_conflicts": len(all_conflicts) > 0,
        "conflicts_count": len(all_conflicts),
        "conflicts": all_conflicts,
        "adjusted_segments": segment_responses,
        "notes": f"检测到 {len(all_conflicts)} 个冲突" if all_conflicts else "未检测到冲突",
    })


@router.post("/conflicts/resolve", response_model=APIResponse)
async def resolve_conflicts(
    plan_id: str,
    db: AsyncSession = Depends(get_db),
):
    plan_stmt = (
        select(TransportPlan).where(TransportPlan.id == plan_id)
    )
    plan_result = await db.execute(plan_stmt)
    plan = plan_result.scalar_one_or_none()
    if not plan:
        return APIResponse(code=404, message="运输方案不存在")

    seg_stmt = (
        select(TransportSegment)
        .where(TransportSegment.plan_id == plan_id)
        .order_by(TransportSegment.segment_order.asc())
    )
    seg_result = await db.execute(seg_stmt)
    segments = list(seg_result.scalars().all())

    segment_responses = [_segment_to_response(seg) for seg in segments]
    resolution_result = await ConflictResolver.resolve_schedule_conflicts(db, segment_responses, plan_id=plan_id)

    final_segments = []
    if resolution_result.resolution_applied:
        for adj_seg in resolution_result.adjusted_segments:
            for orig_seg in segments:
                if orig_seg.id == adj_seg.id:
                    orig_seg.planned_departure_time = adj_seg.planned_departure_time
                    orig_seg.planned_arrival_time = adj_seg.planned_arrival_time
                    orig_seg.duration_hours = adj_seg.duration_hours
                    if adj_seg.extra_data:
                        if orig_seg.extra_data is None:
                            orig_seg.extra_data = {}
                        if isinstance(orig_seg.extra_data, dict):
                            for k, v in adj_seg.extra_data.items():
                                orig_seg.extra_data[k] = v
                        else:
                            orig_seg.extra_data = dict(adj_seg.extra_data)
                    break

        if resolution_result.adjusted_segments:
            last_seg = max(resolution_result.adjusted_segments, key=lambda s: s.planned_arrival_time)
            plan.estimated_delivery_time = last_seg.planned_arrival_time

        await db.commit()

        for orig_seg in segments:
            await db.refresh(orig_seg)
        await db.refresh(plan)

        final_segments = [_segment_to_response(orig_seg) for orig_seg in segments]

        for idx, fs in enumerate(final_segments):
            for adj in resolution_result.adjusted_segments:
                if adj.id == fs.id and adj.extra_data:
                    if fs.extra_data is None:
                        fs.extra_data = {}
                    if isinstance(fs.extra_data, dict):
                        for k, v in adj.extra_data.items():
                            if k not in fs.extra_data:
                                fs.extra_data[k] = v
    else:
        final_segments = segment_responses

    return success_response({
        "plan_id": plan_id,
        "has_conflicts": resolution_result.has_conflicts,
        "conflicts_count": len(resolution_result.conflicts),
        "resolution_applied": resolution_result.resolution_applied,
        "conflicts": resolution_result.conflicts,
        "notes": resolution_result.notes,
        "adjusted_segments": final_segments,
    })
