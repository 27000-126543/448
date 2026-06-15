import uuid
from typing import List, Optional, Tuple
from datetime import datetime
from sqlalchemy import select, func, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.exception import Notification
from app.core.events import event_bus, EventType, EventMessage, EventRecipientType
from app.services.websocket_manager import websocket_manager
import logging

logger = logging.getLogger(__name__)


class NotificationService:

    @staticmethod
    async def create_notification(
        db: AsyncSession,
        order_id: str,
        event_type: str,
        title: str,
        content: str,
        recipient_type: str,
        recipient_id: Optional[int] = None,
        data: Optional[dict] = None,
    ) -> Notification:
        notification = Notification(
            notification_no=f"NF{datetime.now().strftime('%Y%m%d%H%M%S')}{uuid.uuid4().hex[:6].upper()}",
            order_id=order_id,
            event_type=event_type,
            title=title,
            content=content,
            recipient_type=recipient_type,
            recipient_id=recipient_id,
            data=data or {},
        )
        db.add(notification)
        await db.commit()
        await db.refresh(notification)
        return notification

    @staticmethod
    async def push_to_shipper(order_id: str, event_type: str, data: dict):
        message = {
            "type": "notification",
            "event_type": event_type,
            "order_id": order_id,
            "data": data,
            "timestamp": datetime.utcnow().isoformat(),
        }
        for client_id, connection in websocket_manager.active_connections.items():
            if connection["client_type"] == EventRecipientType.SHIPPER.value:
                await websocket_manager.send_personal_message(client_id, message)

    @staticmethod
    async def push_to_carrier(order_id: str, event_type: str, data: dict):
        message = {
            "type": "notification",
            "event_type": event_type,
            "order_id": order_id,
            "data": data,
            "timestamp": datetime.utcnow().isoformat(),
        }
        for client_id, connection in websocket_manager.active_connections.items():
            if connection["client_type"] == EventRecipientType.CARRIER.value:
                await websocket_manager.send_personal_message(client_id, message)

    @staticmethod
    async def push_to_dispatch_center(order_id: str, event_type: str, data: dict):
        message = {
            "type": "notification",
            "event_type": event_type,
            "order_id": order_id,
            "data": data,
            "timestamp": datetime.utcnow().isoformat(),
        }
        for client_id, connection in websocket_manager.active_connections.items():
            if connection["client_type"] == EventRecipientType.DISPATCH_CENTER.value:
                await websocket_manager.send_personal_message(client_id, message)

    @staticmethod
    async def mark_notification_read(db: AsyncSession, notification_id: int):
        result = await db.execute(select(Notification).where(Notification.id == notification_id))
        notification = result.scalar_one_or_none()
        if notification:
            notification.is_read = True
            notification.read_at = datetime.utcnow()
            await db.commit()
            await db.refresh(notification)
        return notification

    @staticmethod
    async def get_user_notifications(
        db: AsyncSession,
        user_id: int,
        unread_only: bool = False,
        page: int = 1,
        page_size: int = 20,
    ) -> Tuple[List[Notification], int]:
        stmt = select(Notification).where(Notification.recipient_id == user_id)
        if unread_only:
            stmt = stmt.where(Notification.is_read == False)

        count_stmt = select(func.count()).select_from(stmt.subquery())
        total_result = await db.execute(count_stmt)
        total = total_result.scalar()

        stmt = stmt.order_by(Notification.created_at.desc())
        stmt = stmt.offset((page - 1) * page_size).limit(page_size)
        result = await db.execute(stmt)
        notifications = list(result.scalars().all())

        return notifications, total

    @staticmethod
    async def _handle_order_created(event: EventMessage):
        await NotificationService.push_to_dispatch_center(
            order_id=event.order_id,
            event_type=event.event_type.value,
            data=event.data,
        )

    @staticmethod
    async def _handle_order_status_updated(event: EventMessage):
        await NotificationService.push_to_shipper(
            order_id=event.order_id,
            event_type=event.event_type.value,
            data=event.data,
        )
        await NotificationService.push_to_carrier(
            order_id=event.order_id,
            event_type=event.event_type.value,
            data=event.data,
        )
        await NotificationService.push_to_dispatch_center(
            order_id=event.order_id,
            event_type=event.event_type.value,
            data=event.data,
        )

    @staticmethod
    async def _handle_dispatch_event(event: EventMessage):
        await NotificationService.push_to_dispatch_center(
            order_id=event.order_id,
            event_type=event.event_type.value,
            data=event.data,
        )

    @staticmethod
    async def _handle_transport_exception(event: EventMessage):
        await NotificationService.push_to_shipper(
            order_id=event.order_id,
            event_type=event.event_type.value,
            data=event.data,
        )
        await NotificationService.push_to_carrier(
            order_id=event.order_id,
            event_type=event.event_type.value,
            data=event.data,
        )
        await NotificationService.push_to_dispatch_center(
            order_id=event.order_id,
            event_type=event.event_type.value,
            data=event.data,
        )

    @staticmethod
    async def _handle_handover_event(event: EventMessage):
        await NotificationService.push_to_shipper(
            order_id=event.order_id,
            event_type=event.event_type.value,
            data=event.data,
        )
        await NotificationService.push_to_carrier(
            order_id=event.order_id,
            event_type=event.event_type.value,
            data=event.data,
        )

    @staticmethod
    async def _handle_customs_event(event: EventMessage):
        await NotificationService.push_to_dispatch_center(
            order_id=event.order_id,
            event_type=event.event_type.value,
            data=event.data,
        )

    @staticmethod
    async def _handle_settlement_event(event: EventMessage):
        await NotificationService.push_to_shipper(
            order_id=event.order_id,
            event_type=event.event_type.value,
            data=event.data,
        )
        await NotificationService.push_to_carrier(
            order_id=event.order_id,
            event_type=event.event_type.value,
            data=event.data,
        )

    @staticmethod
    def subscribe_event_handlers():
        event_bus.subscribe(EventType.ORDER_CREATED, NotificationService._handle_order_created)
        event_bus.subscribe(EventType.ORDER_STATUS_UPDATED, NotificationService._handle_order_status_updated)
        event_bus.subscribe(EventType.DISPATCH_PLAN_GENERATED, NotificationService._handle_dispatch_event)
        event_bus.subscribe(EventType.DISPATCH_CONFLICT_DETECTED, NotificationService._handle_dispatch_event)
        event_bus.subscribe(EventType.RESOURCE_ASSIGNED, NotificationService._handle_dispatch_event)
        event_bus.subscribe(EventType.HANDOVER_STARTED, NotificationService._handle_handover_event)
        event_bus.subscribe(EventType.HANDOVER_COMPLETED, NotificationService._handle_handover_event)
        event_bus.subscribe(EventType.HANDOVER_EXCEPTION, NotificationService._handle_handover_event)
        event_bus.subscribe(EventType.CUSTOMS_SUBMITTED, NotificationService._handle_customs_event)
        event_bus.subscribe(EventType.CUSTOMS_REVIEW_REQUIRED, NotificationService._handle_customs_event)
        event_bus.subscribe(EventType.CUSTOMS_CLEARED, NotificationService._handle_customs_event)
        event_bus.subscribe(EventType.CUSTOMS_LOCKED, NotificationService._handle_customs_event)
        event_bus.subscribe(EventType.TRANSPORT_DELAY, NotificationService._handle_transport_exception)
        event_bus.subscribe(EventType.TRANSPORT_DAMAGE, NotificationService._handle_transport_exception)
        event_bus.subscribe(EventType.TRANSPORT_DEVIATION, NotificationService._handle_transport_exception)
        event_bus.subscribe(EventType.REASSIGNMENT_PROPOSED, NotificationService._handle_transport_exception)
        event_bus.subscribe(EventType.REASSIGNMENT_CONFIRMED, NotificationService._handle_transport_exception)
        event_bus.subscribe(EventType.SETTLEMENT_GENERATED, NotificationService._handle_settlement_event)
        event_bus.subscribe(EventType.SETTLEMENT_CONFIRMED, NotificationService._handle_settlement_event)
        event_bus.subscribe(EventType.SETTLEMENT_DISPUTED, NotificationService._handle_settlement_event)
        event_bus.subscribe(EventType.REPORT_GENERATED, NotificationService._handle_dispatch_event)
