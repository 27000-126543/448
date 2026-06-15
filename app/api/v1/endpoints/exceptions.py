from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.schemas.common import APIResponse, success_response
from app.services.exception_service import ExceptionService
from app.schemas.exception import TransportExceptionCreate, WorkOrderCreate

router = APIRouter(prefix="/exceptions", tags=["异常管理"])


@router.post("", response_model=APIResponse)
async def create_transport_exception(
    exception_data: TransportExceptionCreate,
    db: AsyncSession = Depends(get_db),
):
    exception = await ExceptionService.create_exception(db, exception_data)
    return success_response(exception, "异常记录创建成功")


@router.get("", response_model=APIResponse)
async def list_transport_exceptions(
    order_id: Optional[str] = None,
    exception_type: Optional[str] = None,
    severity: Optional[str] = None,
    status: Optional[str] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    from sqlalchemy import select, func, and_
    from app.models.exception import TransportException

    stmt = select(TransportException)
    conditions = []
    if order_id:
        conditions.append(TransportException.order_id == order_id)
    if exception_type:
        conditions.append(TransportException.exception_type == exception_type)
    if severity:
        conditions.append(TransportException.severity == severity)
    if status:
        conditions.append(TransportException.status == status)
    if conditions:
        stmt = stmt.where(and_(*conditions))

    count_stmt = select(func.count()).select_from(stmt.subquery())
    total = (await db.execute(count_stmt)).scalar()

    stmt = stmt.order_by(TransportException.created_at.desc())
    stmt = stmt.offset((page - 1) * page_size).limit(page_size)
    result = await db.execute(stmt)
    exceptions = list(result.scalars().all())

    return success_response({
        "items": exceptions,
        "total": total,
        "page": page,
        "page_size": page_size,
    })


@router.get("/{exception_id}", response_model=APIResponse)
async def get_transport_exception(
    exception_id: str,
    db: AsyncSession = Depends(get_db),
):
    from sqlalchemy import select
    from app.models.exception import TransportException

    result = await db.execute(select(TransportException).where(TransportException.id == exception_id))
    exception = result.scalar_one_or_none()
    if not exception:
        return APIResponse(code=404, message="异常记录不存在")
    return success_response(exception)


@router.post("/{exception_id}/reassignment", response_model=APIResponse)
async def generate_reassignment(
    exception_id: str,
    db: AsyncSession = Depends(get_db),
):
    from sqlalchemy import select
    from app.models.exception import TransportException

    result = await db.execute(select(TransportException).where(TransportException.id == exception_id))
    exception = result.scalar_one_or_none()
    if not exception:
        return APIResponse(code=404, message="异常记录不存在")

    proposal = await ExceptionService.generate_reassignment_proposal(db, exception.order_id, exception)
    return success_response(proposal, "改派方案已生成")


@router.post("/reassignments/{proposal_id}/confirm", response_model=APIResponse)
async def confirm_reassignment(
    proposal_id: str,
    plan_index: int,
    confirmer_id: int,
    db: AsyncSession = Depends(get_db),
):
    result = await ExceptionService.confirm_reassignment(db, proposal_id, plan_index, confirmer_id)
    return success_response(result, "改派已确认")


@router.post("/detect/delay", response_model=APIResponse)
async def detect_delay(
    segment_id: str,
    delay_minutes: float,
    db: AsyncSession = Depends(get_db),
):
    result = await ExceptionService.detect_delay_exception(db, segment_id, delay_minutes)
    return success_response(result)


@router.post("/detect/damage", response_model=APIResponse)
async def detect_damage(
    order_id: str,
    segment_id: str,
    damage_data: dict,
    db: AsyncSession = Depends(get_db),
):
    result = await ExceptionService.detect_damage_exception(db, order_id, segment_id, damage_data)
    return success_response(result)


@router.post("/work-orders", response_model=APIResponse)
async def create_work_order(
    work_order_data: WorkOrderCreate,
    db: AsyncSession = Depends(get_db),
):
    work_order = await ExceptionService.create_work_order(db, work_order_data)
    return success_response(work_order, "工单创建成功")


@router.get("/work-orders", response_model=APIResponse)
async def list_work_orders(
    order_id: Optional[str] = None,
    work_order_type: Optional[str] = None,
    status: Optional[str] = None,
    assignee_id: Optional[int] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    from sqlalchemy import select, func, and_
    from app.models.work_order import WorkOrder

    stmt = select(WorkOrder)
    conditions = []
    if order_id:
        conditions.append(WorkOrder.order_id == order_id)
    if work_order_type:
        conditions.append(WorkOrder.work_order_type == work_order_type)
    if status:
        conditions.append(WorkOrder.status == status)
    if assignee_id:
        conditions.append(WorkOrder.assignee_id == assignee_id)
    if conditions:
        stmt = stmt.where(and_(*conditions))

    count_stmt = select(func.count()).select_from(stmt.subquery())
    total = (await db.execute(count_stmt)).scalar()

    stmt = stmt.order_by(WorkOrder.priority.desc(), WorkOrder.created_at.desc())
    stmt = stmt.offset((page - 1) * page_size).limit(page_size)
    result = await db.execute(stmt)
    work_orders = list(result.scalars().all())

    return success_response({
        "items": work_orders,
        "total": total,
        "page": page,
        "page_size": page_size,
    })


@router.post("/work-orders/{work_order_id}/assign-nearest", response_model=APIResponse)
async def assign_work_order_to_nearest_station(
    work_order_id: str,
    city: str,
    db: AsyncSession = Depends(get_db),
):
    result = await ExceptionService.assign_work_order_to_nearest(db, work_order_id, city)
    return success_response(result, "工单已分配")
