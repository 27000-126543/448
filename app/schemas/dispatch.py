from typing import Optional, List, Dict, Any
from datetime import datetime
from pydantic import BaseModel, Field
from app.schemas.common import TransportMode


class ScoreBreakdown(BaseModel):
    cost_score: float = Field(default=0.0, description="成本评分 0-100")
    time_score: float = Field(default=0.0, description="时效评分 0-100")
    reliability_score: float = Field(default=0.0, description="可靠性评分 0-100")
    transit_score: float = Field(default=0.0, description="换乘评分 0-100")
    overall_score: float = Field(default=0.0, description="综合评分 0-100")


class ResourceAllocation(BaseModel):
    resource_id: str
    resource_code: str
    mode: TransportMode
    carrier_id: Optional[int] = None
    carrier_name: Optional[str] = None
    capacity_weight: float
    capacity_volume: float
    assigned_weight: float
    assigned_volume: float
    utilization_rate: float
    reliability_score: float


class SegmentResponse(BaseModel):
    id: Optional[str] = None
    segment_order: int
    mode: TransportMode
    origin_station_id: Optional[int] = None
    origin_station_name: Optional[str] = None
    origin_city: str
    origin_address: Optional[str] = None
    destination_station_id: Optional[int] = None
    destination_station_name: Optional[str] = None
    destination_city: str
    destination_address: Optional[str] = None
    resource_id: Optional[str] = None
    resource_code: Optional[str] = None
    carrier_id: Optional[int] = None
    carrier_name: Optional[str] = None
    planned_departure_time: datetime
    planned_arrival_time: datetime
    distance_km: Optional[float] = None
    duration_hours: float
    assigned_weight: float
    assigned_volume: float
    cost: float
    cost_breakdown: Optional[Dict[str, Any]] = None
    status: Optional[str] = "pending"
    resource_allocation: Optional[ResourceAllocation] = None
    extra_data: Optional[Dict[str, Any]] = None

    class Config:
        from_attributes = True


class TransportPlanResponse(BaseModel):
    id: Optional[str] = None
    plan_no: Optional[str] = None
    order_id: str
    plan_name: str
    total_distance: Optional[float] = None
    total_cost: float
    estimated_duration_hours: float
    estimated_delivery_time: datetime
    mode_combinations: Optional[str] = None
    transit_count: int = 0
    is_cross_border: bool = False
    reliability_score: float = 0.0
    cost_score: float = 0.0
    time_score: float = 0.0
    overall_score: float = 0.0
    score: Optional[ScoreBreakdown] = None
    rank: Optional[int] = None
    is_selected: bool = False
    segments: List[SegmentResponse]
    extra_data: Optional[Dict[str, Any]] = None
    created_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class DispatchResult(BaseModel):
    order_id: str
    order_no: str
    plans_count: int
    plans: List[TransportPlanResponse]
    recommended_plan_id: Optional[str] = None
    dispatch_time: datetime = Field(default_factory=datetime.utcnow)
    notes: Optional[str] = None


class DispatchRequest(BaseModel):
    order_id: str
    priority: Optional[int] = None
    constraints: Optional[Dict[str, Any]] = None


class ConflictDetail(BaseModel):
    conflict_type: str
    resource_id: Optional[str] = None
    station_id: Optional[int] = None
    conflict_time: datetime
    conflict_end_time: Optional[datetime] = None
    severity: str
    description: str


class ConflictResolutionResult(BaseModel):
    has_conflicts: bool
    conflicts: List[ConflictDetail]
    adjusted_segments: List[SegmentResponse]
    resolution_applied: bool
    notes: Optional[str] = None
