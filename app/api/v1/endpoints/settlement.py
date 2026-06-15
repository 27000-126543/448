from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.schemas.common import APIResponse, success_response
from app.services.settlement_service import SettlementService
from app.schemas.settlement import SettlementConfirmRequest, SettlementDisputeRequest, SettlementDisputeResolveRequest

router = APIRouter(prefix="/settlements", tags=["费用结算"])


@router.post("/orders/{order_id}/generate", response_model=APIResponse)
async def generate_settlement(
    order_id: str,
    db: AsyncSession = Depends(get_db),
):
    settlement = await SettlementService.generate_settlement(db, order_id)
    return success_response(settlement, "结算单生成成功")


@router.get("", response_model=APIResponse)
async def list_settlements(
    order_id: Optional[str] = None,
    shipper_id: Optional[int] = None,
    status: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    from sqlalchemy import select, func, and_
    from app.models.settlement import Settlement

    stmt = select(Settlement)
    conditions = []
    if order_id:
        conditions.append(Settlement.order_id == order_id)
    if shipper_id:
        conditions.append(Settlement.shipper_id == shipper_id)
    if status:
        conditions.append(Settlement.status == status)
    if conditions:
        stmt = stmt.where(and_(*conditions))

    count_stmt = select(func.count()).select_from(stmt.subquery())
    total = (await db.execute(count_stmt)).scalar()

    stmt = stmt.order_by(Settlement.created_at.desc())
    stmt = stmt.offset((page - 1) * page_size).limit(page_size)
    result = await db.execute(stmt)
    settlements = list(result.scalars().all())

    return success_response({
        "items": settlements,
        "total": total,
        "page": page,
        "page_size": page_size,
    })


@router.get("/{settlement_id}", response_model=APIResponse)
async def get_settlement(
    settlement_id: str,
    db: AsyncSession = Depends(get_db),
):
    from sqlalchemy import select
    from app.models.settlement import Settlement

    result = await db.execute(select(Settlement).where(Settlement.id == settlement_id))
    settlement = result.scalar_one_or_none()
    if not settlement:
        return APIResponse(code=404, message="结算单不存在")
    return success_response(settlement)


@router.post("/{settlement_id}/confirm", response_model=APIResponse)
async def confirm_settlement(
    settlement_id: str,
    confirm_data: SettlementConfirmRequest,
    db: AsyncSession = Depends(get_db),
):
    settlement = await SettlementService.confirm_settlement(db, settlement_id, confirm_data.confirmer_id)
    return success_response(settlement, "结算已确认")


@router.post("/{settlement_id}/dispute", response_model=APIResponse)
async def submit_dispute(
    settlement_id: str,
    dispute_data: SettlementDisputeRequest,
    db: AsyncSession = Depends(get_db),
):
    settlement = await SettlementService.submit_dispute(
        db, settlement_id, dispute_data.item_id, dispute_data.dispute_reason
    )
    return success_response(settlement, "争议已提交")


@router.post("/{settlement_id}/resolve-dispute", response_model=APIResponse)
async def resolve_dispute(
    settlement_id: str,
    resolve_data: SettlementDisputeResolveRequest,
    db: AsyncSession = Depends(get_db),
):
    settlement = await SettlementService.resolve_dispute(db, settlement_id, resolve_data.resolution)
    return success_response(settlement, "争议已解决")


@router.get("/contract-rates", response_model=APIResponse)
async def list_contract_rates(
    carrier_id: Optional[int] = None,
    mode: Optional[str] = None,
    route_origin: Optional[str] = None,
    route_destination: Optional[str] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    from sqlalchemy import select, func, and_
    from app.models.settlement import ContractRate

    stmt = select(ContractRate).where(ContractRate.is_active == True)
    conditions = []
    if carrier_id:
        conditions.append(ContractRate.carrier_id == carrier_id)
    if mode:
        conditions.append(ContractRate.mode == mode)
    if route_origin:
        conditions.append(ContractRate.route_origin == route_origin)
    if route_destination:
        conditions.append(ContractRate.route_destination == route_destination)
    if conditions:
        stmt = stmt.where(and_(*conditions))

    count_stmt = select(func.count()).select_from(stmt.subquery())
    total = (await db.execute(count_stmt)).scalar()

    stmt = stmt.order_by(ContractRate.created_at.desc())
    stmt = stmt.offset((page - 1) * page_size).limit(page_size)
    result = await db.execute(stmt)
    rates = list(result.scalars().all())

    return success_response({
        "items": rates,
        "total": total,
        "page": page,
        "page_size": page_size,
    })
