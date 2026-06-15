from sqlalchemy import Column, String, Integer, DateTime, Float, Text, Boolean, ForeignKey, JSON
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.core.database import Base


class Handover(Base):
    __tablename__ = "handovers"

    id = Column(String(32), primary_key=True, index=True)
    order_id = Column(String(32), ForeignKey("orders.id"), index=True, nullable=False)
    from_segment_id = Column(String(32), ForeignKey("transport_segments.id"), index=True)
    to_segment_id = Column(String(32), ForeignKey("transport_segments.id"), index=True)
    from_mode = Column(String(16), index=True)
    to_mode = Column(String(16), index=True)

    station_id = Column(Integer, ForeignKey("transport_stations.id"))
    station_name = Column(String(128))
    station_city = Column(String(64))

    planned_handover_time = Column(DateTime(timezone=True), nullable=False, index=True)
    actual_handover_start_time = Column(DateTime(timezone=True))
    actual_handover_end_time = Column(DateTime(timezone=True))

    handover_duration_minutes = Column(Float)

    expected_quantity = Column(Float)
    expected_weight = Column(Float)
    expected_volume = Column(Float)

    actual_quantity = Column(Float)
    actual_weight = Column(Float)
    actual_volume = Column(Float)

    quantity_diff = Column(Float, default=0)
    weight_diff = Column(Float, default=0)
    volume_diff = Column(Float, default=0)

    handover_order_no = Column(String(64), index=True)
    goods_condition = Column(String(32), default="normal")
    status = Column(String(32), default="pending", index=True)
    has_exception = Column(Boolean, default=False)
    exception_description = Column(Text)

    operator_from = Column(String(128))
    operator_to = Column(String(128))

    documents = Column(JSON, default=[])
    photos = Column(JSON, default=[])
    signatures = Column(JSON, default={})

    remarks = Column(Text)
    extra_data = Column(JSON, default={})
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    from_segment = relationship("TransportSegment", foreign_keys=[from_segment_id], back_populates="handovers_from")
    to_segment = relationship("TransportSegment", foreign_keys=[to_segment_id], back_populates="handovers_to")
    work_orders = relationship("WorkOrder", back_populates="handover")
