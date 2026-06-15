from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.schemas.common import APIResponse, success_response
from app.services.order_service import OrderService
from app.services.dispatch_engine import DispatchEngine
from app.services.conflict_resolver import ConflictResolver

router = APIRouter(prefix="/dispatch", tags=["智能调度"])


@router.post("/orders/{order_id}/plans", response_model=APIResponse)
async def generate_transport_plans(
    order_id: str,
    db: AsyncSession = Depends(get_db),
):
    order = await OrderService.get_order(db, order_id)
    plans = await DispatchEngine.generate_transport_plans(db, order)
    return success_response(plans, "联运方案生成成功")


@router.get("/orders/{order_id}/plans", response_model=APIResponse)
async def get_order_transport_plans(
    order_id: str,
    db: AsyncSession = Depends(get_db),
):
    from sqlalchemy import select
    from app.models.transport import TransportPlan

    result = await db.execute(
        select(TransportPlan)
        .where(TransportPlan.order_id == order_id)
        .order_by(TransportPlan.rank.asc())
    )
    plans = list(result.scalars().all())
    return success_response(plans)


@router.post("/orders/{order_id}/plans/{plan_id}/select", response_model=APIResponse)
async def select_transport_plan(
    order_id: str,
    plan_id: str,
    db: AsyncSession = Depends(get_db),
):
    from sqlalchemy import select, update
    from app.models.transport import TransportPlan
    from app.models.order import Order
    from app.schemas.order import OrderStatusUpdate
    from app.schemas.common import OrderStatus

    result = await db.execute(select(TransportPlan).where(TransportPlan.id == plan_id, TransportPlan.order_id == order_id))
    plan = result.scalar_one_or_none()
    if not plan:
        return APIResponse(code=404, message="运输方案不存在")

    await db.execute(update(TransportPlan).where(TransportPlan.order_id == order_id).values(is_selected=False))
    plan.is_selected = True

    order = await OrderService.get_order(db, order_id)
    order.selected_plan_id = plan_id
    order.total_cost = plan.total_cost
    order.estimated_delivery_time = plan.estimated_delivery_time

    await OrderService.update_status(db, order_id, OrderStatusUpdate(
        status=OrderStatus.PLANNED,
        reason="选择运输方案",
    ))

    await db.commit()

    from app.core.events import event_bus, EventMessage, EventType, EventRecipientType
    await event_bus.publish(EventMessage(
        event_type=EventType.DISPATCH_PLAN_GENERATED,
        order_id=order_id,
        data={"plan_id": plan_id, "total_cost": plan.total_cost},
        recipients=[EventRecipientType.SHIPPER, EventRecipientType.DISPATCH_CENTER],
    ))

    return success_response({"plan_id": plan_id}, "方案已选定")


@router.get("/resources", response_model=APIResponse)
async def list_transport_resources(
    mode: Optional[str] = None,
    status: Optional[str] = None,
    city: Optional[str] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    from sqlalchemy import select, func, and_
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
    resource_id: str,
    db: AsyncSession = Depends(get_db),
):
    from datetime import datetime, timedelta
    now = datetime.utcnow()
    future = now + timedelta(days=7)
    conflicts = await ConflictResolver.check_resource_conflict(db, resource_id, now, future)
    return success_response({"conflicts": conflicts})


@router.post("/conflicts/resolve", response_model=APIResponse)
async def resolve_conflicts(
    order_id: str,
    db: AsyncSession = Depends(get_db),
):
    from sqlalchemy import select
    from app.models.transport import TransportSegment

    result = await db.execute(
        select(TransportSegment).where(TransportSegment.order_id == order_id)
    )
    segments = list(result.scalars().all())
    result_data = await ConflictResolver.resolve_schedule_conflicts(db, segments)
    return success_response(result_data)
