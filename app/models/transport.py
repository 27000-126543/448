from sqlalchemy import Column, String, Integer, DateTime, Float, Text, Boolean, ForeignKey, JSON, UniqueConstraint
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.core.database import Base
from app.schemas.common import TransportMode


class TransportResource(Base):
    __tablename__ = "transport_resources"

    id = Column(String(32), primary_key=True, index=True)
    resource_code = Column(String(64), unique=True, index=True, nullable=False)
    mode = Column(String(16), nullable=False, index=True)
    name = Column(String(128), nullable=False)
    description = Column(String(512))

    license_plate = Column(String(64))
    carrier_id = Column(Integer, ForeignKey("users.id"), index=True)
    carrier_name = Column(String(128))
    capacity_weight = Column(Float, nullable=False)
    capacity_volume = Column(Float, nullable=False)
    current_load_weight = Column(Float, default=0)
    current_load_volume = Column(Float, default=0)

    current_location = Column(String(128))
    current_lat = Column(Float)
    current_lng = Column(Float)
    destination_location = Column(String(128))

    departure_station = Column(String(128), index=True)
    arrival_station = Column(String(128), index=True)
    departure_time = Column(DateTime(timezone=True), index=True)
    arrival_time = Column(DateTime(timezone=True), index=True)

    base_rate_per_km = Column(Float)
    base_rate_per_weight = Column(Float)
    base_rate_per_volume = Column(Float)

    status = Column(String(32), default="available", index=True)
    utilization_rate = Column(Float, default=0)
    reliability_score = Column(Float, default=100)

    is_active = Column(Boolean, default=True)
    extra_data = Column(JSON, default={})
    last_update_time = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        UniqueConstraint('resource_code', name='uq_resource_code'),
    )

    segments = relationship("TransportSegment", back_populates="resource")


class Station(Base):
    __tablename__ = "transport_stations"

    id = Column(Integer, primary_key=True, autoincrement=True)
    station_code = Column(String(32), unique=True, index=True, nullable=False)
    name = Column(String(128), nullable=False)
    mode = Column(String(16), nullable=False, index=True)
    city = Column(String(64), index=True)
    address = Column(String(512))
    lat = Column(Float)
    lng = Column(Float)
    contact_person = Column(String(64))
    contact_phone = Column(String(20))
    capacity = Column(Integer)
    is_active = Column(Boolean, default=True)
    extra_data = Column(JSON, default={})
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class TransportPlan(Base):
    __tablename__ = "transport_plans"

    id = Column(String(32), primary_key=True, index=True)
    plan_no = Column(String(64), unique=True, index=True, nullable=True)
    order_id = Column(String(32), ForeignKey("orders.id"), index=True, nullable=False)
    plan_name = Column(String(256), nullable=False)

    total_distance = Column(Float)
    total_cost = Column(Float, nullable=False)
    estimated_duration_hours = Column(Float, nullable=False)
    estimated_delivery_time = Column(DateTime(timezone=True), nullable=False)

    mode_combinations = Column(String(128))
    transit_count = Column(Integer, default=0)
    is_cross_border = Column(Boolean, default=False)

    reliability_score = Column(Float, default=0)
    cost_score = Column(Float, default=0)
    time_score = Column(Float, default=0)
    overall_score = Column(Float, default=0)
    rank = Column(Integer)

    is_selected = Column(Boolean, default=False)
    is_active = Column(Boolean, default=True)
    extra_data = Column(JSON, default={})
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    order = relationship("Order", back_populates="transport_plans", foreign_keys=[order_id])
    segments = relationship("TransportSegment", back_populates="plan", cascade="all, delete-orphan")


class TransportSegment(Base):
    __tablename__ = "transport_segments"

    id = Column(String(32), primary_key=True, index=True)
    plan_id = Column(String(32), ForeignKey("transport_plans.id"), index=True, nullable=False)
    order_id = Column(String(32), ForeignKey("orders.id"), index=True, nullable=False)
    segment_order = Column(Integer, nullable=False)

    mode = Column(String(16), nullable=False, index=True)

    origin_station_id = Column(Integer, ForeignKey("transport_stations.id"))
    origin_station_name = Column(String(128))
    origin_city = Column(String(64))
    origin_address = Column(String(512))
    origin_lat = Column(Float)
    origin_lng = Column(Float)

    destination_station_id = Column(Integer, ForeignKey("transport_stations.id"))
    destination_station_name = Column(String(128))
    destination_city = Column(String(64))
    destination_address = Column(String(512))
    destination_lat = Column(Float)
    destination_lng = Column(Float)

    resource_id = Column(String(32), ForeignKey("transport_resources.id"), index=True)
    resource_code = Column(String(64))
    carrier_id = Column(Integer, ForeignKey("users.id"))
    carrier_name = Column(String(128))

    planned_departure_time = Column(DateTime(timezone=True), nullable=False, index=True)
    planned_arrival_time = Column(DateTime(timezone=True), nullable=False, index=True)
    actual_departure_time = Column(DateTime(timezone=True), index=True)
    actual_arrival_time = Column(DateTime(timezone=True), index=True)

    distance_km = Column(Float)
    duration_hours = Column(Float)
    assigned_weight = Column(Float)
    assigned_volume = Column(Float)
    cost = Column(Float)
    cost_breakdown = Column(JSON, default={})

    status = Column(String(32), default="pending", index=True)
    lock_status = Column(String(32), default="unlocked")
    handover_status = Column(String(32), default="pending")

    driver_name = Column(String(64))
    driver_phone = Column(String(20))
    remarks = Column(Text)
    extra_data = Column(JSON, default={})
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    plan = relationship("TransportPlan", back_populates="segments")
    order = relationship("Order", back_populates="segments")
    resource = relationship("TransportResource", back_populates="segments")
    handovers_from = relationship("Handover", foreign_keys="Handover.from_segment_id", back_populates="from_segment")
    handovers_to = relationship("Handover", foreign_keys="Handover.to_segment_id", back_populates="to_segment")
