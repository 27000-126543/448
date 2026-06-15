from typing import Optional, List, Dict, Any
from datetime import datetime
from pydantic import BaseModel, Field
from app.schemas.common import OrderStatus, TransportMode


class OrderCreate(BaseModel):
    shipper_id: Optional[int] = None
    shipper_name: str = Field(..., min_length=1, max_length=128)
    shipper_phone: Optional[str] = None

    consignee_name: str = Field(..., min_length=1, max_length=128)
    consignee_phone: Optional[str] = None

    origin_city: str = Field(..., min_length=1, max_length=64)
    origin_address: str = Field(..., min_length=1, max_length=512)
    origin_lat: Optional[float] = None
    origin_lng: Optional[float] = None

    destination_city: str = Field(..., min_length=1, max_length=64)
    destination_address: str = Field(..., min_length=1, max_length=512)
    destination_lat: Optional[float] = None
    destination_lng: Optional[float] = None

    goods_name: str = Field(..., min_length=1, max_length=256)
    goods_category: Optional[str] = None
    hs_code: Optional[str] = None
    quantity: float = Field(..., gt=0)
    weight: float = Field(..., gt=0)
    volume: float = Field(..., gt=0)
    unit: Optional[str] = "件"
    declared_value: Optional[float] = None
    goods_description: Optional[str] = None

    time_sensitivity: str = Field(default="normal", pattern="^(urgent|normal|economy)$")
    delivery_deadline: Optional[datetime] = None
    pickup_time: Optional[datetime] = None
    cost_budget: Optional[float] = None

    priority: Optional[int] = Field(default=5, ge=1, le=10)
    is_customs_required: bool = False
    is_cross_border: bool = False
    remarks: Optional[str] = None
    extra_data: Optional[Dict[str, Any]] = None


class OrderUpdate(BaseModel):
    shipper_phone: Optional[str] = None
    consignee_name: Optional[str] = None
    consignee_phone: Optional[str] = None
    origin_address: Optional[str] = None
    destination_address: Optional[str] = None
    goods_description: Optional[str] = None
    delivery_deadline: Optional[datetime] = None
    cost_budget: Optional[float] = None
    priority: Optional[int] = Field(default=None, ge=1, le=10)
    remarks: Optional[str] = None
    extra_data: Optional[Dict[str, Any]] = None


class OrderStatusUpdate(BaseModel):
    status: OrderStatus
    reason: Optional[str] = None
    operator_id: Optional[int] = None
    operator_name: Optional[str] = None


class OrderResponse(BaseModel):
    id: str
    order_no: str
    shipper_id: Optional[int]
    shipper_name: str
    shipper_phone: Optional[str]
    consignee_name: str
    consignee_phone: Optional[str]
    origin_city: str
    origin_address: str
    origin_lat: Optional[float]
    origin_lng: Optional[float]
    destination_city: str
    destination_address: str
    destination_lat: Optional[float]
    destination_lng: Optional[float]
    goods_name: str
    goods_category: Optional[str]
    hs_code: Optional[str]
    quantity: float
    weight: float
    volume: float
    unit: Optional[str]
    declared_value: Optional[float]
    goods_description: Optional[str]
    time_sensitivity: str
    delivery_deadline: Optional[datetime]
    pickup_time: Optional[datetime]
    cost_budget: Optional[float]
    status: OrderStatus
    priority: int
    is_customs_required: bool
    is_cross_border: bool
    selected_plan_id: Optional[str]
    total_cost: Optional[float]
    estimated_delivery_time: Optional[datetime]
    actual_delivery_time: Optional[datetime]
    remarks: Optional[str]
    extra_data: Optional[Dict[str, Any]]
    created_at: datetime
    updated_at: Optional[datetime]

    class Config:
        from_attributes = True


class OrderListQuery(BaseModel):
    shipper_id: Optional[int] = None
    status: Optional[OrderStatus] = None
    origin_city: Optional[str] = None
    destination_city: Optional[str] = None
    is_cross_border: Optional[bool] = None
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None
    keyword: Optional[str] = None
