import uuid
from typing import List, Optional, Tuple
from datetime import datetime
from sqlalchemy import select, func, and_, or_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.order import Order, OrderStatusLog
from app.schemas.order import OrderCreate, OrderUpdate, OrderStatusUpdate, OrderListQuery
from app.schemas.common import OrderStatus, PaginatedResponse
from app.core.exceptions import OrderNotFoundException
from app.core.events import event_bus, EventMessage, EventType, EventRecipientType
from app.core.redis_client import get_redis


def generate_order_no() -> str:
    now = datetime.now()
    prefix = "LD" + now.strftime("%Y%m%d")
    return prefix + uuid.uuid4().hex[:8].upper()


class OrderService:
    @staticmethod
    async def create_order(db: AsyncSession, order_data: OrderCreate) -> Order:
        order = Order(
            id=uuid.uuid4().hex,
            order_no=generate_order_no(),
            **order_data.model_dump(exclude_none=True),
            status=OrderStatus.PENDING.value,
        )
        db.add(order)

        status_log = OrderStatusLog(
            order_id=order.id,
            from_status=None,
            to_status=OrderStatus.PENDING.value,
            operator_name="system",
            reason="订单创建",
        )
        db.add(status_log)

        await db.commit()
        await db.refresh(order)

        await event_bus.publish(EventMessage(
            event_type=EventType.ORDER_CREATED,
            order_id=order.id,
            data={"order_id": order.id, "order_no": order.order_no, "shipper_name": order.shipper_name},
            recipients=[EventRecipientType.SHIPPER, EventRecipientType.DISPATCH_CENTER],
        ))

        redis = await get_redis()
        await redis.set(f"order:{order.id}", order.id)

        return order

    @staticmethod
    async def get_order(db: AsyncSession, order_id: str) -> Order:
        result = await db.execute(select(Order).where(Order.id == order_id))
        order = result.scalar_one_or_none()
        if not order:
            raise OrderNotFoundException(order_id)
        return order

    @staticmethod
    async def get_order_by_no(db: AsyncSession, order_no: str) -> Order:
        result = await db.execute(select(Order).where(Order.order_no == order_no))
        order = result.scalar_one_or_none()
        if not order:
            raise OrderNotFoundException(order_no)
        return order

    @staticmethod
    async def list_orders(
        db: AsyncSession,
        query: OrderListQuery,
        page: int = 1,
        page_size: int = 20,
    ) -> Tuple[List[Order], int]:
        stmt = select(Order)
        conditions = []

        if query.shipper_id:
            conditions.append(Order.shipper_id == query.shipper_id)
        if query.status:
            conditions.append(Order.status == query.status.value)
        if query.origin_city:
            conditions.append(Order.origin_city == query.origin_city)
        if query.destination_city:
            conditions.append(Order.destination_city == query.destination_city)
        if query.is_cross_border is not None:
            conditions.append(Order.is_cross_border == query.is_cross_border)
        if query.start_date:
            conditions.append(Order.created_at >= query.start_date)
        if query.end_date:
            conditions.append(Order.created_at <= query.end_date)
        if query.keyword:
            keyword = f"%{query.keyword}%"
            conditions.append(or_(
                Order.order_no.ilike(keyword),
                Order.shipper_name.ilike(keyword),
                Order.goods_name.ilike(keyword),
            ))

        if conditions:
            stmt = stmt.where(and_(*conditions))

        count_stmt = select(func.count()).select_from(stmt.subquery())
        total_result = await db.execute(count_stmt)
        total = total_result.scalar()

        stmt = stmt.order_by(Order.created_at.desc())
        stmt = stmt.offset((page - 1) * page_size).limit(page_size)
        result = await db.execute(stmt)
        orders = list(result.scalars().all())

        return orders, total

    @staticmethod
    async def update_order(db: AsyncSession, order_id: str, update_data: OrderUpdate) -> Order:
        order = await OrderService.get_order(db, order_id)
        for field, value in update_data.model_dump(exclude_none=True).items():
            setattr(order, field, value)
        await db.commit()
        await db.refresh(order)
        return order

    @staticmethod
    async def update_status(
        db: AsyncSession,
        order_id: str,
        status_data: OrderStatusUpdate,
    ) -> Order:
        order = await OrderService.get_order(db, order_id)
        old_status = order.status
        order.status = status_data.status.value

        status_log = OrderStatusLog(
            order_id=order.id,
            from_status=old_status,
            to_status=status_data.status.value,
            operator_id=status_data.operator_id,
            operator_name=status_data.operator_name or "system",
            reason=status_data.reason,
        )
        db.add(status_log)

        await db.commit()
        await db.refresh(order)

        await event_bus.publish(EventMessage(
            event_type=EventType.ORDER_STATUS_UPDATED,
            order_id=order.id,
            data={
                "order_id": order.id,
                "order_no": order.order_no,
                "from_status": old_status,
                "to_status": status_data.status.value,
                "reason": status_data.reason,
            },
            recipients=[
                EventRecipientType.SHIPPER,
                EventRecipientType.CARRIER,
                EventRecipientType.DISPATCH_CENTER,
            ],
        ))

        return order

    @staticmethod
    async def get_status_logs(db: AsyncSession, order_id: str) -> List[OrderStatusLog]:
        stmt = (
            select(OrderStatusLog)
            .where(OrderStatusLog.order_id == order_id)
            .order_by(OrderStatusLog.created_at.desc())
        )
        result = await db.execute(stmt)
        return list(result.scalars().all())
