from typing import Any, Dict, Generic, List, Optional, TypeVar
from datetime import datetime
from pydantic import BaseModel, Field
from enum import Enum

T = TypeVar("T")


class TransportMode(str, Enum):
    ROAD = "road"
    RAIL = "rail"
    WATER = "water"
    AIR = "air"


class OrderStatus(str, Enum):
    PENDING = "pending"
    PLANNING = "planning"
    PLANNED = "planned"
    IN_TRANSIT = "in_transit"
    IN_CUSTOMS = "in_customs"
    CUSTOMS_CLEARED = "customs_cleared"
    DELIVERED = "delivered"
    COMPLETED = "completed"
    EXCEPTION = "exception"
    CANCELLED = "cancelled"


class CustomsStatus(str, Enum):
    NOT_REQUIRED = "not_required"
    PENDING_SUBMISSION = "pending_submission"
    UNDER_REVIEW = "under_review"
    DOCUMENTS_MISSING = "documents_missing"
    MANUAL_REVIEW = "manual_review"
    CLEARED = "cleared"
    REJECTED = "rejected"
    LOCKED = "locked"


class SettlementStatus(str, Enum):
    PENDING = "pending"
    GENERATED = "generated"
    CONFIRMED = "confirmed"
    DISPUTED = "disputed"
    PAID = "paid"


class WorkOrderStatus(str, Enum):
    PENDING = "pending"
    ASSIGNED = "assigned"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    CLOSED = "closed"


class WorkOrderType(str, Enum):
    HANDOVER_EXCEPTION = "handover_exception"
    DOCUMENT_MISSING = "document_missing"
    TRANSPORT_DAMAGE = "transport_damage"
    CUSTOMS_RISK = "customs_risk"


class PaginationParams(BaseModel):
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)


class PaginatedResponse(BaseModel, Generic[T]):
    items: List[T]
    total: int
    page: int
    page_size: int
    total_pages: int


class APIResponse(BaseModel, Generic[T]):
    code: int = Field(default=200)
    message: str = Field(default="success")
    data: Optional[T] = None
    timestamp: datetime = Field(default_factory=datetime.utcnow)


def success_response(data: Any = None, message: str = "success") -> APIResponse:
    return APIResponse(code=200, message=message, data=data)


def error_response(code: int, message: str, data: Any = None) -> APIResponse:
    return APIResponse(code=code, message=message, data=data)
