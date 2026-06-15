from typing import Optional, List, Dict, Any
from datetime import datetime
from pydantic import BaseModel, Field
from app.schemas.common import SettlementStatus, TransportMode


class ContractRateResponse(BaseModel):
    id: int
    carrier_id: int
    carrier_name: Optional[str] = None
    mode: TransportMode
    route_origin: Optional[str] = None
    route_destination: Optional[str] = None
    base_rate_per_km: Optional[float] = None
    rate_per_ton: Optional[float] = None
    rate_per_cbm: Optional[float] = None
    rate_per_package: Optional[float] = None
    minimum_charge: Optional[float] = None
    discount_rate: Optional[float] = 1.0
    effective_date: Optional[datetime] = None
    expiry_date: Optional[datetime] = None
    is_active: Optional[bool] = True
    extra_terms: Optional[Dict[str, Any]] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class SettlementItemResponse(BaseModel):
    id: int
    settlement_id: str
    segment_id: Optional[str] = None
    carrier_id: Optional[int] = None
    carrier_name: Optional[str] = None
    mode: Optional[str] = None
    item_type: str
    description: Optional[str] = None
    distance_km: Optional[float] = None
    weight: Optional[float] = None
    volume: Optional[float] = None
    unit_price: float
    quantity: Optional[float] = 1
    unit: Optional[str] = None
    amount: float
    percentage: Optional[float] = None
    rate_applied: Optional[float] = None
    is_disputed: Optional[bool] = False
    dispute_reason: Optional[str] = None

    class Config:
        from_attributes = True


class SettlementResponse(BaseModel):
    id: str
    settlement_no: str
    order_id: str
    shipper_id: Optional[int] = None
    shipper_name: Optional[str] = None
    total_amount: float
    currency: Optional[str] = "CNY"
    discount_amount: Optional[float] = 0
    tax_amount: Optional[float] = 0
    final_amount: float
    status: SettlementStatus
    confirmation_deadline: Optional[datetime] = None
    confirmed_at: Optional[datetime] = None
    confirmed_by: Optional[int] = None
    disputed_at: Optional[datetime] = None
    dispute_reason: Optional[str] = None
    dispute_resolved_at: Optional[datetime] = None
    dispute_resolution: Optional[str] = None
    paid_at: Optional[datetime] = None
    payment_method: Optional[str] = None
    payment_ref: Optional[str] = None
    invoice_no: Optional[str] = None
    invoice_url: Optional[str] = None
    remarks: Optional[str] = None
    extra_data: Optional[Dict[str, Any]] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    items: Optional[List[SettlementItemResponse]] = None

    class Config:
        from_attributes = True


class SettlementConfirmRequest(BaseModel):
    confirmer_id: int
    confirmer_name: Optional[str] = None
    remarks: Optional[str] = None


class SettlementDisputeRequest(BaseModel):
    item_id: Optional[int] = None
    dispute_reason: str = Field(..., min_length=1, max_length=1024)
    dispute_amount: Optional[float] = None
    evidence_urls: Optional[List[str]] = None
    reporter_id: Optional[int] = None
    reporter_name: Optional[str] = None


class SettlementDisputeResolveRequest(BaseModel):
    resolution: str = Field(..., min_length=1, max_length=1024)
    adjust_amount: Optional[float] = None
    resolver_id: int
    resolver_name: Optional[str] = None
