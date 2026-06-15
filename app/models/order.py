from sqlalchemy import Column, String, Integer, DateTime, Float, Text, Boolean, ForeignKey, JSON
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.core.database import Base
from app.schemas.common import OrderStatus, TransportMode


class Order(Base):
    __tablename__ = "orders"

    id = Column(String(32), primary_key=True, index=True)
    order_no = Column(String(64), unique=True, index=True, nullable=False)
    shipper_id = Column(Integer, ForeignKey("users.id"), index=True)
    shipper_name = Column(String(128), nullable=False)
    shipper_phone = Column(String(20))
    consignee_name = Column(String(128), nullable=False)
    consignee_phone = Column(String(20))

    origin_city = Column(String(64), nullable=False, index=True)
    origin_address = Column(String(512), nullable=False)
    origin_lat = Column(Float)
    origin_lng = Column(Float)

    destination_city = Column(String(64), nullable=False, index=True)
    destination_address = Column(String(512), nullable=False)
    destination_lat = Column(Float)
    destination_lng = Column(Float)

    goods_name = Column(String(256), nullable=False)
    goods_category = Column(String(64), index=True)
    hs_code = Column(String(32), index=True)
    quantity = Column(Float, nullable=False)
    weight = Column(Float, nullable=False)
    volume = Column(Float, nullable=False)
    unit = Column(String(16))
    declared_value = Column(Float)
    goods_description = Column(Text)

    time_sensitivity = Column(String(32), default="normal")
    delivery_deadline = Column(DateTime(timezone=True))
    pickup_time = Column(DateTime(timezone=True))
    cost_budget = Column(Float)

    status = Column(String(32), default=OrderStatus.PENDING, index=True, nullable=False)
    priority = Column(Integer, default=5)
    is_customs_required = Column(Boolean, default=False)
    is_cross_border = Column(Boolean, default=False)

    selected_plan_id = Column(String(32), ForeignKey("transport_plans.id"))
    total_cost = Column(Float)
    estimated_delivery_time = Column(DateTime(timezone=True))
    actual_delivery_time = Column(DateTime(timezone=True))

    remarks = Column(Text)
    extra_data = Column(JSON, default={})

    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at = Column(DateTime(timezone=True), onupdate=func.now(), index=True)

    transport_plans = relationship("TransportPlan", back_populates="order", foreign_keys="TransportPlan.order_id")
    segments = relationship("TransportSegment", back_populates="order", foreign_keys="TransportSegment.order_id")
    customs = relationship("CustomsDeclaration", back_populates="order", uselist=False)
    settlements = relationship("Settlement", back_populates="order")
    status_logs = relationship("OrderStatusLog", back_populates="order")
    exceptions = relationship("TransportException", back_populates="order")


class OrderStatusLog(Base):
    __tablename__ = "order_status_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    order_id = Column(String(32), ForeignKey("orders.id"), index=True, nullable=False)
    from_status = Column(String(32))
    to_status = Column(String(32), nullable=False)
    operator_id = Column(Integer, ForeignKey("users.id"))
    operator_name = Column(String(128))
    reason = Column(String(512))
    extra_data = Column(JSON, default={})
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)

    order = relationship("Order", back_populates="status_logs")
