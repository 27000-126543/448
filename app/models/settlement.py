from sqlalchemy import Column, String, Integer, DateTime, Float, Text, Boolean, ForeignKey, JSON
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.core.database import Base


class ContractRate(Base):
    __tablename__ = "contract_rates"

    id = Column(Integer, primary_key=True, autoincrement=True)
    carrier_id = Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    carrier_name = Column(String(128))
    mode = Column(String(16), index=True, nullable=False)

    route_origin = Column(String(128), index=True)
    route_destination = Column(String(128), index=True)

    base_rate_per_km = Column(Float)
    rate_per_ton = Column(Float)
    rate_per_cbm = Column(Float)
    rate_per_package = Column(Float)
    minimum_charge = Column(Float)

    discount_rate = Column(Float, default=1.0)
    effective_date = Column(DateTime(timezone=True))
    expiry_date = Column(DateTime(timezone=True))
    is_active = Column(Boolean, default=True)
    extra_terms = Column(JSON, default={})
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())


class Settlement(Base):
    __tablename__ = "settlements"

    id = Column(String(32), primary_key=True, index=True)
    settlement_no = Column(String(64), unique=True, index=True, nullable=False)
    order_id = Column(String(32), ForeignKey("orders.id"), index=True, nullable=False)

    shipper_id = Column(Integer, ForeignKey("users.id"), index=True)
    shipper_name = Column(String(128))

    total_amount = Column(Float, nullable=False)
    currency = Column(String(16), default="CNY")
    discount_amount = Column(Float, default=0)
    tax_amount = Column(Float, default=0)
    final_amount = Column(Float, nullable=False)

    status = Column(String(32), default="pending", index=True)
    confirmation_deadline = Column(DateTime(timezone=True))
    confirmed_at = Column(DateTime(timezone=True))
    confirmed_by = Column(Integer, ForeignKey("users.id"))
    disputed_at = Column(DateTime(timezone=True))
    dispute_reason = Column(Text)
    dispute_resolved_at = Column(DateTime(timezone=True))
    dispute_resolution = Column(Text)

    paid_at = Column(DateTime(timezone=True))
    payment_method = Column(String(64))
    payment_ref = Column(String(128))

    invoice_no = Column(String(64))
    invoice_url = Column(String(512))

    remarks = Column(Text)
    extra_data = Column(JSON, default={})
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    order = relationship("Order", back_populates="settlements")
    items = relationship("SettlementItem", back_populates="settlement", cascade="all, delete-orphan")


class SettlementItem(Base):
    __tablename__ = "settlement_items"

    id = Column(Integer, primary_key=True, autoincrement=True)
    settlement_id = Column(String(32), ForeignKey("settlements.id"), index=True, nullable=False)
    segment_id = Column(String(32), ForeignKey("transport_segments.id"), index=True)
    carrier_id = Column(Integer, ForeignKey("users.id"), index=True)
    carrier_name = Column(String(128))

    mode = Column(String(16), index=True)
    item_type = Column(String(64), nullable=False)
    description = Column(String(512))

    distance_km = Column(Float)
    weight = Column(Float)
    volume = Column(Float)

    unit_price = Column(Float, nullable=False)
    quantity = Column(Float, default=1)
    unit = Column(String(16))
    amount = Column(Float, nullable=False)
    percentage = Column(Float)
    rate_applied = Column(Float)

    is_disputed = Column(Boolean, default=False)
    dispute_reason = Column(Text)

    settlement = relationship("Settlement", back_populates="items")
