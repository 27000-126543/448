from typing import List, Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.schemas.common import APIResponse, PaginatedResponse, success_response, OrderStatus
from app.schemas.order import OrderCreate, OrderUpdate, OrderStatusUpdate, OrderResponse, OrderListQuery
from app.services.order_service import OrderService

router = APIRouter(prefix="/orders", tags=["订单管理"])


@router.post("", response_model=APIResponse[OrderResponse])
async def create_order(
    order_data: OrderCreate,
    db: AsyncSession = Depends(get_db),
):
    order = await OrderService.create_order(db, order_data)
    return success_response(OrderResponse.model_validate(order), "订单创建成功")


@router.get("", response_model=APIResponse[PaginatedResponse[OrderResponse]])
async def list_orders(
    shipper_id: Optional[int] = None,
    status: Optional[OrderStatus] = None,
    origin_city: Optional[str] = None,
    destination_city: Optional[str] = None,
    is_cross_border: Optional[bool] = None,
    keyword: Optional[str] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    query = OrderListQuery(
        shipper_id=shipper_id,
        status=status,
        origin_city=origin_city,
        destination_city=destination_city,
        is_cross_border=is_cross_border,
        keyword=keyword,
    )
    orders, total = await OrderService.list_orders(db, query, page, page_size)
    total_pages = (total + page_size - 1) // page_size
    data = PaginatedResponse(
        items=[OrderResponse.model_validate(o) for o in orders],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )
    return success_response(data)


@router.get("/{order_id}", response_model=APIResponse[OrderResponse])
async def get_order(
    order_id: str,
    db: AsyncSession = Depends(get_db),
):
    order = await OrderService.get_order(db, order_id)
    return success_response(OrderResponse.model_validate(order))


@router.get("/no/{order_no}", response_model=APIResponse[OrderResponse])
async def get_order_by_no(
    order_no: str,
    db: AsyncSession = Depends(get_db),
):
    order = await OrderService.get_order_by_no(db, order_no)
    return success_response(OrderResponse.model_validate(order))


@router.put("/{order_id}", response_model=APIResponse[OrderResponse])
async def update_order(
    order_id: str,
    update_data: OrderUpdate,
    db: AsyncSession = Depends(get_db),
):
    order = await OrderService.update_order(db, order_id, update_data)
    return success_response(OrderResponse.model_validate(order), "订单更新成功")


@router.patch("/{order_id}/status", response_model=APIResponse[OrderResponse])
async def update_order_status(
    order_id: str,
    status_data: OrderStatusUpdate,
    db: AsyncSession = Depends(get_db),
):
    order = await OrderService.update_status(db, order_id, status_data)
    return success_response(OrderResponse.model_validate(order), "订单状态更新成功")


@router.get("/{order_id}/status-logs")
async def get_order_status_logs(
    order_id: str,
    db: AsyncSession = Depends(get_db),
):
    logs = await OrderService.get_status_logs(db, order_id)
    return success_response(logs)
