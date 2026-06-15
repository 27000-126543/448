from typing import Optional, List, Dict, Any
from datetime import datetime
from pydantic import BaseModel, Field
from app.schemas.common import WorkOrderStatus, WorkOrderType


class TransportExceptionCreate(BaseModel):
    order_id: str
    segment_id: Optional[str] = None
    exception_type: str
    severity: Optional[str] = "medium"
    title: str
    description: Optional[str] = None
    current_location: Optional[str] = None
    current_lat: Optional[float] = None
    current_lng: Optional[float] = None
    delay_minutes: Optional[float] = None
    deviation_distance_km: Optional[float] = None
    damage_extent: Optional[str] = None
    damage_value: Optional[float] = None
    affected_quantity: Optional[float] = None
    affected_weight: Optional[float] = None
    reported_by: Optional[int] = None
    reporter_name: Optional[str] = None
    detection_method: Optional[str] = "manual"
    source_data: Optional[Dict[str, Any]] = None
    extra_data: Optional[Dict[str, Any]] = None


class TransportExceptionResponse(BaseModel):
    id: str
    exception_no: str
    order_id: str
    segment_id: Optional[str] = None
    exception_type: str
    severity: Optional[str] = None
    title: str
    description: Optional[str] = None
    current_location: Optional[str] = None
    current_lat: Optional[float] = None
    current_lng: Optional[float] = None
    delay_minutes: Optional[float] = None
    deviation_distance_km: Optional[float] = None
    damage_extent: Optional[str] = None
    damage_value: Optional[float] = None
    affected_quantity: Optional[float] = None
    affected_weight: Optional[float] = None
    reported_by: Optional[int] = None
    reporter_name: Optional[str] = None
    reported_time: Optional[datetime] = None
    detection_method: Optional[str] = None
    source_data: Optional[Dict[str, Any]] = None
    status: Optional[str] = None
    has_reassignment: Optional[bool] = None
    reassignment_id: Optional[str] = None
    resolved_at: Optional[datetime] = None
    resolution_method: Optional[str] = None
    resolution_notes: Optional[str] = None
    impact_assessment: Optional[Dict[str, Any]] = None
    extra_data: Optional[Dict[str, Any]] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class ReassignmentProposalCreate(BaseModel):
    order_id: str
    original_segment_id: Optional[str] = None
    exception_id: Optional[str] = None
    exception_type: Optional[str] = None
    exception_description: Optional[str] = None
    original_plan: Optional[Dict[str, Any]] = None
    proposed_plans: Optional[List[Dict[str, Any]]] = None
    recommended_plan_index: Optional[int] = 0
    shipper_id: Optional[int] = None
    shipper_name: Optional[str] = None
    extra_data: Optional[Dict[str, Any]] = None


class ReassignmentProposalResponse(BaseModel):
    id: str
    order_id: str
    original_segment_id: Optional[str] = None
    exception_id: Optional[str] = None
    exception_type: Optional[str] = None
    exception_description: Optional[str] = None
    original_plan: Optional[Dict[str, Any]] = None
    proposed_plans: Optional[List[Dict[str, Any]]] = None
    recommended_plan_index: Optional[int] = None
    shipper_id: Optional[int] = None
    shipper_name: Optional[str] = None
    status: Optional[str] = None
    confirmed_plan_index: Optional[int] = None
    confirmed_at: Optional[datetime] = None
    confirmed_by: Optional[int] = None
    rejection_reason: Optional[str] = None
    rejected_at: Optional[datetime] = None
    extra_data: Optional[Dict[str, Any]] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class WorkOrderCreate(BaseModel):
    order_id: Optional[str] = None
    handover_id: Optional[str] = None
    declaration_id: Optional[str] = None
    exception_id: Optional[str] = None
    work_order_type: WorkOrderType
    priority: Optional[int] = 5
    risk_level: Optional[str] = "medium"
    title: str
    description: Optional[str] = None
    origin_station: Optional[str] = None
    origin_city: Optional[str] = None
    assigned_station_id: Optional[int] = None
    assigned_station_name: Optional[str] = None
    assignee_id: Optional[int] = None
    assignee_name: Optional[str] = None
    assignee_phone: Optional[str] = None
    sla_deadline: Optional[datetime] = None
    exception_details: Optional[Dict[str, Any]] = None
    creator_id: Optional[int] = None
    creator_name: Optional[str] = None
    extra_data: Optional[Dict[str, Any]] = None


class WorkOrderResponse(BaseModel):
    id: str
    work_order_no: str
    order_id: Optional[str] = None
    handover_id: Optional[str] = None
    declaration_id: Optional[str] = None
    exception_id: Optional[str] = None
    work_order_type: Optional[WorkOrderType] = None
    priority: Optional[int] = None
    risk_level: Optional[str] = None
    title: str
    description: Optional[str] = None
    origin_station: Optional[str] = None
    origin_city: Optional[str] = None
    assigned_station_id: Optional[int] = None
    assigned_station_name: Optional[str] = None
    assignee_id: Optional[int] = None
    assignee_name: Optional[str] = None
    assignee_phone: Optional[str] = None
    status: Optional[WorkOrderStatus] = None
    sla_deadline: Optional[datetime] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    closed_at: Optional[datetime] = None
    exception_details: Optional[Dict[str, Any]] = None
    resolution_notes: Optional[str] = None
    resolution_actions: Optional[List[Dict[str, Any]]] = None
    creator_id: Optional[int] = None
    creator_name: Optional[str] = None
    extra_data: Optional[Dict[str, Any]] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True
