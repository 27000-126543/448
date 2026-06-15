from typing import Optional, List, Dict, Any
from datetime import datetime
from pydantic import BaseModel, Field
from app.schemas.common import CustomsStatus


class CustomsDeclarationCreate(BaseModel):
    order_id: str
    hs_code: Optional[str] = None
    declarant_id: Optional[int] = None
    declarant_name: Optional[str] = None
    declaring_company: Optional[str] = None
    exporter_name: Optional[str] = None
    exporter_address: Optional[str] = None
    importer_name: Optional[str] = None
    importer_address: Optional[str] = None
    origin_country: Optional[str] = None
    destination_country: Optional[str] = None
    departure_port: Optional[str] = None
    arrival_port: Optional[str] = None
    declared_value: Optional[float] = None
    currency: Optional[str] = "CNY"
    goods_description: Optional[str] = None
    specification: Optional[str] = None
    brand: Optional[str] = None
    model: Optional[str] = None
    quantity: Optional[float] = None
    unit: Optional[str] = None
    net_weight: Optional[float] = None
    gross_weight: Optional[float] = None
    package_type: Optional[str] = None
    package_count: Optional[int] = None
    submitted_documents: Optional[List[str]] = None
    trade_agreement: Optional[str] = None
    remarks: Optional[str] = None
    extra_data: Optional[Dict[str, Any]] = None


class CustomsDeclarationUpdate(BaseModel):
    hs_code: Optional[str] = None
    declarant_id: Optional[int] = None
    declarant_name: Optional[str] = None
    declaring_company: Optional[str] = None
    exporter_name: Optional[str] = None
    exporter_address: Optional[str] = None
    importer_name: Optional[str] = None
    importer_address: Optional[str] = None
    origin_country: Optional[str] = None
    destination_country: Optional[str] = None
    departure_port: Optional[str] = None
    arrival_port: Optional[str] = None
    declared_value: Optional[float] = None
    currency: Optional[str] = None
    goods_description: Optional[str] = None
    specification: Optional[str] = None
    brand: Optional[str] = None
    model: Optional[str] = None
    quantity: Optional[float] = None
    unit: Optional[str] = None
    net_weight: Optional[float] = None
    gross_weight: Optional[float] = None
    package_type: Optional[str] = None
    package_count: Optional[int] = None
    submitted_documents: Optional[List[str]] = None
    trade_agreement: Optional[str] = None
    remarks: Optional[str] = None
    extra_data: Optional[Dict[str, Any]] = None


class CustomsDeclarationResponse(BaseModel):
    id: str
    order_id: str
    declaration_no: Optional[str] = None
    hs_code: Optional[str] = None
    hs_code_name: Optional[str] = None
    trade_agreement: Optional[str] = None
    declarant_id: Optional[int] = None
    declarant_name: Optional[str] = None
    declaring_company: Optional[str] = None
    exporter_name: Optional[str] = None
    exporter_address: Optional[str] = None
    importer_name: Optional[str] = None
    importer_address: Optional[str] = None
    origin_country: Optional[str] = None
    destination_country: Optional[str] = None
    departure_port: Optional[str] = None
    arrival_port: Optional[str] = None
    declared_value: Optional[float] = None
    currency: Optional[str] = None
    tariff_amount: Optional[float] = None
    vat_amount: Optional[float] = None
    other_fees: Optional[float] = None
    total_tax: Optional[float] = None
    goods_description: Optional[str] = None
    specification: Optional[str] = None
    brand: Optional[str] = None
    model: Optional[str] = None
    quantity: Optional[float] = None
    unit: Optional[str] = None
    net_weight: Optional[float] = None
    gross_weight: Optional[float] = None
    package_type: Optional[str] = None
    package_count: Optional[int] = None
    submitted_documents: Optional[List[str]] = None
    missing_documents: Optional[List[str]] = None
    risk_items: Optional[List[Dict[str, Any]]] = None
    document_check_passed: Optional[bool] = None
    status: Optional[CustomsStatus] = None
    is_locked: Optional[bool] = None
    lock_reason: Optional[str] = None
    review_officer_id: Optional[int] = None
    review_officer_name: Optional[str] = None
    review_notes: Optional[str] = None
    review_result: Optional[str] = None
    submission_time: Optional[datetime] = None
    review_start_time: Optional[datetime] = None
    clearance_time: Optional[datetime] = None
    rejection_time: Optional[datetime] = None
    remarks: Optional[str] = None
    extra_data: Optional[Dict[str, Any]] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class CustomsReviewTaskResponse(BaseModel):
    id: int
    declaration_id: str
    order_id: Optional[str] = None
    task_type: Optional[str] = None
    risk_level: Optional[str] = None
    reason: Optional[str] = None
    missing_items: Optional[List[Dict[str, Any]]] = None
    risk_details: Optional[List[Dict[str, Any]]] = None
    assignee_id: Optional[int] = None
    assignee_name: Optional[str] = None
    status: Optional[str] = None
    priority: Optional[int] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    result: Optional[str] = None
    resolution_notes: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class HSCodeResponse(BaseModel):
    id: int
    code: str
    name: str
    description: Optional[str] = None
    category: Optional[str] = None
    tariff_rate: Optional[float] = None
    vat_rate: Optional[float] = None
    is_restricted: Optional[bool] = None
    required_documents: Optional[List[str]] = None
    trade_agreement_rates: Optional[Dict[str, Any]] = None
    notes: Optional[str] = None
    is_active: Optional[bool] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class DocumentCheckResult(BaseModel):
    is_complete: bool
    submitted_documents: List[str]
    missing_documents: List[str]
    risk_items: List[Dict[str, Any]]
    notes: Optional[str] = None
