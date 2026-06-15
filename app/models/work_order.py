from sqlalchemy import Column, String, Integer, DateTime, Float, Text, Boolean, ForeignKey, JSON
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.core.database import Base


class WorkOrder(Base):
    __tablename__ = "work_orders"

    id = Column(String(32), primary_key=True, index=True)
    work_order_no = Column(String(64), unique=True, index=True, nullable=False)
    order_id = Column(String(32), ForeignKey("orders.id"), index=True)
    handover_id = Column(String(32), ForeignKey("handovers.id"), index=True)
    declaration_id = Column(String(32), ForeignKey("customs_declarations.id"), index=True)
    exception_id = Column(String(32), ForeignKey("transport_exceptions.id"), index=True)

    work_order_type = Column(String(64), nullable=False, index=True)
    priority = Column(Integer, default=5)
    risk_level = Column(String(32), default="medium")
    title = Column(String(256), nullable=False)
    description = Column(Text)

    origin_station = Column(String(128))
    origin_city = Column(String(64))
    assigned_station_id = Column(Integer, ForeignKey("transport_stations.id"), index=True)
    assigned_station_name = Column(String(128))

    assignee_id = Column(Integer, ForeignKey("users.id"), index=True)
    assignee_name = Column(String(128))
    assignee_phone = Column(String(20))

    status = Column(String(32), default="pending", index=True)

    sla_deadline = Column(DateTime(timezone=True))
    started_at = Column(DateTime(timezone=True))
    completed_at = Column(DateTime(timezone=True))
    closed_at = Column(DateTime(timezone=True))

    exception_details = Column(JSON, default={})
    resolution_notes = Column(Text)
    resolution_actions = Column(JSON, default=[])

    creator_id = Column(Integer, ForeignKey("users.id"))
    creator_name = Column(String(128))

    extra_data = Column(JSON, default={})
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    handover = relationship("Handover", back_populates="work_orders")


class WorkOrderLog(Base):
    __tablename__ = "work_order_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    work_order_id = Column(String(32), ForeignKey("work_orders.id"), index=True, nullable=False)
    action = Column(String(64), nullable=False)
    from_status = Column(String(32))
    to_status = Column(String(32))
    operator_id = Column(Integer, ForeignKey("users.id"))
    operator_name = Column(String(128))
    notes = Column(Text)
    extra_data = Column(JSON, default={})
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)


class ReassignmentProposal(Base):
    __tablename__ = "reassignment_proposals"

    id = Column(String(32), primary_key=True, index=True)
    order_id = Column(String(32), ForeignKey("orders.id"), index=True, nullable=False)
    original_segment_id = Column(String(32), ForeignKey("transport_segments.id"), index=True)
    exception_id = Column(String(32), ForeignKey("transport_exceptions.id"), index=True)

    exception_type = Column(String(64))
    exception_description = Column(Text)

    original_plan = Column(JSON, default={})
    proposed_plans = Column(JSON, default=[])
    recommended_plan_index = Column(Integer, default=0)

    shipper_id = Column(Integer, ForeignKey("users.id"), index=True)
    shipper_name = Column(String(128))

    status = Column(String(32), default="pending", index=True)
    confirmed_plan_index = Column(Integer)
    confirmed_at = Column(DateTime(timezone=True))
    confirmed_by = Column(Integer, ForeignKey("users.id"))
    rejection_reason = Column(Text)
    rejected_at = Column(DateTime(timezone=True))

    extra_data = Column(JSON, default={})
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
