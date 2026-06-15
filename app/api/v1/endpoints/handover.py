from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.schemas.common import APIResponse, success_response
from app.services.handover_service import HandoverService
from app.schemas.handover import HandoverCreate, HandoverVerifyRequest

router = APIRouter(tags=["交接管理"])


@router.post("", response_model=APIResponse)
async def create_handover(
    handover_data: HandoverCreate,
    db: AsyncSession = Depends(get_db),
):
    handover = await HandoverService.create_handover(
        db,
        handover_data.order_id,
        handover_data.from_segment_id,
        handover_data.to_segment_id,
        handover_data.model_dump(),
    )
    return success_response(handover, "交接记录创建成功")


@router.get("", response_model=APIResponse)
async def list_handovers(
    order_id: Optional[str] = None,
    station_id: Optional[int] = None,
    status: Optional[str] = None,
    has_exception: Optional[bool] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    from sqlalchemy import select, func, and_
    from app.models.handover import Handover

    stmt = select(Handover)
    conditions = []
    if order_id:
        conditions.append(Handover.order_id == order_id)
    if station_id:
        conditions.append(Handover.station_id == station_id)
    if status:
        conditions.append(Handover.status == status)
    if has_exception is not None:
        conditions.append(Handover.has_exception == has_exception)
    if conditions:
        stmt = stmt.where(and_(*conditions))

    count_stmt = select(func.count()).select_from(stmt.subquery())
    total = (await db.execute(count_stmt)).scalar()

    stmt = stmt.order_by(Handover.planned_handover_time.desc())
    stmt = stmt.offset((page - 1) * page_size).limit(page_size)
    result = await db.execute(stmt)
    handovers = list(result.scalars().all())

    return success_response({
        "items": handovers,
        "total": total,
        "page": page,
        "page_size": page_size,
    })


@router.get("/{handover_id}", response_model=APIResponse)
async def get_handover(
    handover_id: str,
    db: AsyncSession = Depends(get_db),
):
    from sqlalchemy import select
    from app.models.handover import Handover

    result = await db.execute(select(Handover).where(Handover.id == handover_id))
    handover = result.scalar_one_or_none()
    if not handover:
        return APIResponse(code=404, message="交接记录不存在")
    return success_response(handover)


@router.post("/{handover_id}/verify", response_model=APIResponse)
async def verify_handover(
    handover_id: str,
    verify_data: HandoverVerifyRequest,
    db: AsyncSession = Depends(get_db),
):
    handover, work_order, verify_result = await HandoverService.verify_handover_consistency(db, handover_id, verify_data)
    response_data = {
        "handover": {
            "id": handover.id,
            "handover_order_no": handover.handover_order_no,
            "status": handover.status,
            "has_exception": handover.has_exception,
            "quantity_diff": handover.quantity_diff,
            "weight_diff": handover.weight_diff,
            "volume_diff": handover.volume_diff,
        },
        "verify_result": verify_result,
    }
    if work_order:
        response_data["work_order"] = {
            "id": work_order.id,
            "work_order_no": work_order.work_order_no,
            "title": work_order.title,
            "status": work_order.status,
        }
    return success_response(response_data, "校验完成" if not handover.has_exception else "校验发现异常，已生成工单")


@router.post("/{handover_id}/exception", response_model=APIResponse)
async def handle_handover_exception(
    handover_id: str,
    exception_data: dict,
    db: AsyncSession = Depends(get_db),
):
    result = await HandoverService.handle_handover_exception(db, handover_id, exception_data)
    return success_response(result, "异常已处理")


@router.post("/{handover_id}/complete", response_model=APIResponse)
async def complete_handover(
    handover_id: str,
    operator_from: str,
    operator_to: str,
    db: AsyncSession = Depends(get_db),
):
    operator_data = {
        "operator_from": operator_from,
        "operator_to": operator_to,
    }
    handover = await HandoverService.complete_handover(db, handover_id, operator_data)
    return success_response(handover, "交接完成")
