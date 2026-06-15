from typing import Optional, List, Dict, Any
from datetime import datetime
from pydantic import BaseModel, Field
from app.schemas.common import TransportMode


class HandoverCreate(BaseModel):
    order_id: str
    from_segment_id: Optional[str] = None
    to_segment_id: Optional[str] = None
    station_id: Optional[int] = None
    station_name: Optional[str] = None
    station_city: Optional[str] = None
    planned_handover_time: datetime
    expected_quantity: Optional[float] = None
    expected_weight: Optional[float] = None
    expected_volume: Optional[float] = None
    from_mode: Optional[TransportMode] = None
    to_mode: Optional[TransportMode] = None
    documents: Optional[List[Dict[str, Any]]] = None
    remarks: Optional[str] = None
    extra_data: Optional[Dict[str, Any]] = None


class HandoverVerifyRequest(BaseModel):
    actual_quantity: float
    actual_weight: float
    actual_volume: float
    goods_condition: Optional[str] = "normal"
    photos: Optional[List[str]] = None
    operator_id: Optional[int] = None
    operator_name: Optional[str] = None
    remarks: Optional[str] = None


class HandoverResponse(BaseModel):
    id: str
    handover_order_no: Optional[str] = None
    order_id: str
    from_segment_id: Optional[str] = None
    to_segment_id: Optional[str] = None
    from_mode: Optional[str] = None
    to_mode: Optional[str] = None
    station_id: Optional[int] = None
    station_name: Optional[str] = None
    station_city: Optional[str] = None
    planned_handover_time: Optional[datetime] = None
    actual_handover_start_time: Optional[datetime] = None
    actual_handover_end_time: Optional[datetime] = None
    handover_duration_minutes: Optional[float] = None
    expected_quantity: Optional[float] = None
    expected_weight: Optional[float] = None
    expected_volume: Optional[float] = None
    actual_quantity: Optional[float] = None
    actual_weight: Optional[float] = None
    actual_volume: Optional[float] = None
    quantity_diff: Optional[float] = 0
    weight_diff: Optional[float] = 0
    volume_diff: Optional[float] = 0
    goods_condition: Optional[str] = None
    status: Optional[str] = None
    has_exception: Optional[bool] = False
    exception_description: Optional[str] = None
    operator_from: Optional[str] = None
    operator_to: Optional[str] = None
    documents: Optional[List[Dict[str, Any]]] = None
    photos: Optional[List[str]] = None
    signatures: Optional[Dict[str, Any]] = None
    remarks: Optional[str] = None
    extra_data: Optional[Dict[str, Any]] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class HandoverExceptionReport(BaseModel):
    handover_id: str
    handover_order_no: Optional[str] = None
    order_id: str
    exception_type: str
    severity: Optional[str] = "medium"
    title: str
    description: str
    quantity_diff: Optional[float] = 0
    weight_diff: Optional[float] = 0
    volume_diff: Optional[float] = 0
    quantity_diff_rate: Optional[float] = 0
    weight_diff_rate: Optional[float] = 0
    volume_diff_rate: Optional[float] = 0
    work_order_id: Optional[str] = None
    work_order_no: Optional[str] = None
    reported_by: Optional[str] = None
    reported_time: Optional[datetime] = None
    resolution_notes: Optional[str] = None
