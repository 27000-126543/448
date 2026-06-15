from sqlalchemy import Column, String, Integer, DateTime, Float, Text, Boolean, ForeignKey, JSON
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.core.database import Base


class TransportException(Base):
    __tablename__ = "transport_exceptions"

    id = Column(String(32), primary_key=True, index=True)
    exception_no = Column(String(64), unique=True, index=True, nullable=False)
    order_id = Column(String(32), ForeignKey("orders.id"), index=True, nullable=False)
    segment_id = Column(String(32), ForeignKey("transport_segments.id"), index=True)

    exception_type = Column(String(64), nullable=False, index=True)
    severity = Column(String(32), default="medium", index=True)
    title = Column(String(256), nullable=False)
    description = Column(Text)

    current_location = Column(String(256))
    current_lat = Column(Float)
    current_lng = Column(Float)

    delay_minutes = Column(Float)
    deviation_distance_km = Column(Float)
    damage_extent = Column(String(64))
    damage_value = Column(Float)
    affected_quantity = Column(Float)
    affected_weight = Column(Float)

    reported_by = Column(Integer, ForeignKey("users.id"))
    reporter_name = Column(String(128))
    reported_time = Column(DateTime(timezone=True))

    detection_method = Column(String(64), default="manual")
    source_data = Column(JSON, default={})

    status = Column(String(32), default="pending", index=True)
    has_reassignment = Column(Boolean, default=False)
    reassignment_id = Column(String(32), ForeignKey("reassignment_proposals.id"))

    resolved_at = Column(DateTime(timezone=True))
    resolution_method = Column(String(64))
    resolution_notes = Column(Text)
    impact_assessment = Column(JSON, default={})

    extra_data = Column(JSON, default={})
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    order = relationship("Order", back_populates="exceptions")


class Notification(Base):
    __tablename__ = "notifications"

    id = Column(Integer, primary_key=True, autoincrement=True)
    notification_no = Column(String(64), unique=True, index=True)
    order_id = Column(String(32), ForeignKey("orders.id"), index=True)

    event_type = Column(String(128), nullable=False, index=True)
    title = Column(String(256), nullable=False)
    content = Column(Text)
    data = Column(JSON, default={})

    recipient_type = Column(String(64), index=True)
    recipient_id = Column(Integer, ForeignKey("users.id"), index=True)
    recipient_name = Column(String(128))
    recipient_phone = Column(String(20))
    recipient_email = Column(String(128))

    channels = Column(JSON, default=["app_push"])
    is_read = Column(Boolean, default=False)
    read_at = Column(DateTime(timezone=True))
    push_status = Column(JSON, default={})

    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)


class DailyReport(Base):
    __tablename__ = "daily_reports"

    id = Column(Integer, primary_key=True, autoincrement=True)
    report_date = Column(String(16), unique=True, index=True, nullable=False)

    total_orders = Column(Integer, default=0)
    new_orders = Column(Integer, default=0)
    completed_orders = Column(Integer, default=0)
    cancelled_orders = Column(Integer, default=0)
    exception_orders = Column(Integer, default=0)
    in_transit_orders = Column(Integer, default=0)

    road_orders = Column(Integer, default=0)
    rail_orders = Column(Integer, default=0)
    water_orders = Column(Integer, default=0)
    air_orders = Column(Integer, default=0)
    multimodal_orders = Column(Integer, default=0)

    road_on_time_rate = Column(Float, default=0)
    rail_on_time_rate = Column(Float, default=0)
    water_on_time_rate = Column(Float, default=0)
    air_on_time_rate = Column(Float, default=0)
    overall_on_time_rate = Column(Float, default=0)

    average_handover_time_minutes = Column(Float, default=0)
    total_handover_count = Column(Integer, default=0)
    handover_exception_count = Column(Integer, default=0)
    handover_exception_rate = Column(Float, default=0)

    customs_declarations = Column(Integer, default=0)
    customs_cleared = Column(Integer, default=0)
    customs_pending = Column(Integer, default=0)
    customs_avg_duration_hours = Column(Float, default=0)
    customs_exception_count = Column(Integer, default=0)

    total_settlement_amount = Column(Float, default=0)
    settlement_generated = Column(Integer, default=0)
    settlement_confirmed = Column(Integer, default=0)
    settlement_disputed = Column(Integer, default=0)
    settlement_paid = Column(Integer, default=0)
    settlement_rate = Column(Float, default=0)

    delay_exceptions = Column(Integer, default=0)
    damage_exceptions = Column(Integer, default=0)
    deviation_exceptions = Column(Integer, default=0)
    reassignment_count = Column(Integer, default=0)
    reassignment_success_rate = Column(Float, default=0)

    route_stats = Column(JSON, default={})
    shipper_stats = Column(JSON, default={})
    carrier_stats = Column(JSON, default={})

    file_url = Column(String(512))
    generated_at = Column(DateTime(timezone=True), server_default=func.now())


class MonthlyReport(Base):
    __tablename__ = "monthly_reports"

    id = Column(Integer, primary_key=True, autoincrement=True)
    report_month = Column(String(16), unique=True, index=True, nullable=False)

    total_orders = Column(Integer, default=0)
    completed_orders = Column(Integer, default=0)
    cancelled_orders = Column(Integer, default=0)
    exception_orders = Column(Integer, default=0)
    total_revenue = Column(Float, default=0)
    overall_on_time_rate = Column(Float, default=0)
    customer_satisfaction_rate = Column(Float, default=0)

    road_orders = Column(Integer, default=0)
    rail_orders = Column(Integer, default=0)
    water_orders = Column(Integer, default=0)
    air_orders = Column(Integer, default=0)

    road_on_time_rate = Column(Float, default=0)
    rail_on_time_rate = Column(Float, default=0)
    water_on_time_rate = Column(Float, default=0)
    air_on_time_rate = Column(Float, default=0)

    average_handover_time_minutes = Column(Float, default=0)
    total_handover_count = Column(Integer, default=0)
    handover_exception_count = Column(Integer, default=0)
    handover_exception_rate = Column(Float, default=0)

    customs_declarations = Column(Integer, default=0)
    customs_cleared = Column(Integer, default=0)
    customs_pending = Column(Integer, default=0)
    customs_avg_duration_hours = Column(Float, default=0)
    customs_exception_count = Column(Integer, default=0)

    total_settlement_amount = Column(Float, default=0)
    settlement_generated = Column(Integer, default=0)
    settlement_confirmed = Column(Integer, default=0)
    settlement_disputed = Column(Integer, default=0)
    settlement_paid = Column(Integer, default=0)
    settlement_rate = Column(Float, default=0)

    delay_exceptions = Column(Integer, default=0)
    damage_exceptions = Column(Integer, default=0)
    deviation_exceptions = Column(Integer, default=0)

    mode_stats = Column(JSON, default={})
    route_stats = Column(JSON, default={})
    shipper_stats = Column(JSON, default={})

    generated_at = Column(DateTime(timezone=True), server_default=func.now())
