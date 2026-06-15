from enum import Enum
from typing import Any, Dict, List, Callable, Awaitable
from datetime import datetime
from pydantic import BaseModel, Field


class EventType(str, Enum):
    ORDER_CREATED = "order.created"
    ORDER_STATUS_UPDATED = "order.status_updated"
    DISPATCH_PLAN_GENERATED = "dispatch.plan_generated"
    DISPATCH_CONFLICT_DETECTED = "dispatch.conflict_detected"
    RESOURCE_ASSIGNED = "resource.assigned"
    HANDOVER_STARTED = "handover.started"
    HANDOVER_COMPLETED = "handover.completed"
    HANDOVER_EXCEPTION = "handover.exception"
    CUSTOMS_SUBMITTED = "customs.submitted"
    CUSTOMS_REVIEW_REQUIRED = "customs.review_required"
    CUSTOMS_CLEARED = "customs.cleared"
    CUSTOMS_LOCKED = "customs.locked"
    TRANSPORT_DELAY = "transport.delay"
    TRANSPORT_DAMAGE = "transport.damage"
    TRANSPORT_DEVIATION = "transport.deviation"
    REASSIGNMENT_PROPOSED = "reassignment.proposed"
    REASSIGNMENT_CONFIRMED = "reassignment.confirmed"
    SETTLEMENT_GENERATED = "settlement.generated"
    SETTLEMENT_CONFIRMED = "settlement.confirmed"
    SETTLEMENT_DISPUTED = "settlement.disputed"
    REPORT_GENERATED = "report.generated"
    NOTIFICATION_PUSHED = "notification.pushed"


class EventRecipientType(str, Enum):
    SHIPPER = "shipper"
    CARRIER = "carrier"
    DISPATCH_CENTER = "dispatch_center"
    STATION_STAFF = "station_staff"
    CUSTOMS_OFFICER = "customs_officer"
    ALL = "all"


class EventMessage(BaseModel):
    event_type: EventType
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    data: Dict[str, Any] = Field(default_factory=dict)
    recipients: List[EventRecipientType] = Field(default_factory=lambda: [EventRecipientType.ALL])
    order_id: str = None
    metadata: Dict[str, Any] = Field(default_factory=dict)


class EventBus:
    _instance: "EventBus" = None
    _handlers: Dict[EventType, List[Callable[[EventMessage], Awaitable[None]]]] = {}

    @classmethod
    def get_instance(cls) -> "EventBus":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def subscribe(self, event_type: EventType, handler: Callable[[EventMessage], Awaitable[None]]):
        if event_type not in self._handlers:
            self._handlers[event_type] = []
        self._handlers[event_type].append(handler)

    async def publish(self, event: EventMessage):
        handlers = self._handlers.get(event.event_type, [])
        for handler in handlers:
            try:
                await handler(event)
            except Exception:
                pass


event_bus = EventBus.get_instance()
