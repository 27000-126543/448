from sqlalchemy import Column, String, Integer, DateTime, Float, Text, Boolean, ForeignKey, JSON
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.core.database import Base


class HSCode(Base):
    __tablename__ = "hs_codes"

    id = Column(Integer, primary_key=True, autoincrement=True)
    code = Column(String(32), unique=True, index=True, nullable=False)
    name = Column(String(512), nullable=False)
    description = Column(Text)
    category = Column(String(128), index=True)
    tariff_rate = Column(Float)
    vat_rate = Column(Float)
    is_restricted = Column(Boolean, default=False)
    required_documents = Column(JSON, default=[])
    trade_agreement_rates = Column(JSON, default={})
    notes = Column(Text)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())


class TradeAgreement(Base):
    __tablename__ = "trade_agreements"

    id = Column(Integer, primary_key=True, autoincrement=True)
    code = Column(String(32), unique=True, index=True, nullable=False)
    name = Column(String(256), nullable=False)
    countries = Column(JSON, default=[])
    description = Column(Text)
    preferential_rates = Column(JSON, default={})
    is_active = Column(Boolean, default=True)
    effective_date = Column(DateTime(timezone=True))
    expiry_date = Column(DateTime(timezone=True))
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class CustomsDocument(Base):
    __tablename__ = "customs_documents"

    id = Column(Integer, primary_key=True, autoincrement=True)
    document_type = Column(String(64), nullable=False, index=True)
    document_name = Column(String(256), nullable=False)
    required_for = Column(JSON, default=[])
    template_url = Column(String(512))
    description = Column(Text)
    is_mandatory = Column(Boolean, default=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class CustomsDeclaration(Base):
    __tablename__ = "customs_declarations"

    id = Column(String(32), primary_key=True, index=True)
    order_id = Column(String(32), ForeignKey("orders.id"), unique=True, index=True, nullable=False)
    declaration_no = Column(String(64), unique=True, index=True)

    hs_code = Column(String(32), index=True)
    hs_code_name = Column(String(512))
    trade_agreement = Column(String(128))

    declarant_id = Column(Integer, ForeignKey("users.id"))
    declarant_name = Column(String(128))
    declaring_company = Column(String(256))

    exporter_name = Column(String(256))
    exporter_address = Column(String(512))
    importer_name = Column(String(256))
    importer_address = Column(String(512))

    origin_country = Column(String(64))
    destination_country = Column(String(64))
    departure_port = Column(String(128))
    arrival_port = Column(String(128))

    declared_value = Column(Float)
    currency = Column(String(16), default="CNY")
    tariff_amount = Column(Float, default=0)
    vat_amount = Column(Float, default=0)
    other_fees = Column(Float, default=0)
    total_tax = Column(Float, default=0)

    goods_description = Column(Text)
    specification = Column(String(256))
    brand = Column(String(128))
    model = Column(String(128))
    quantity = Column(Float)
    unit = Column(String(16))
    net_weight = Column(Float)
    gross_weight = Column(Float)
    package_type = Column(String(64))
    package_count = Column(Integer)

    submitted_documents = Column(JSON, default=[])
    missing_documents = Column(JSON, default=[])
    risk_items = Column(JSON, default=[])
    document_check_passed = Column(Boolean, default=False)

    status = Column(String(32), default="pending_submission", index=True)
    is_locked = Column(Boolean, default=False)
    lock_reason = Column(String(512))

    review_officer_id = Column(Integer, ForeignKey("users.id"))
    review_officer_name = Column(String(128))
    review_notes = Column(Text)
    review_result = Column(String(64))

    submission_time = Column(DateTime(timezone=True))
    review_start_time = Column(DateTime(timezone=True))
    clearance_time = Column(DateTime(timezone=True))
    rejection_time = Column(DateTime(timezone=True))

    remarks = Column(Text)
    extra_data = Column(JSON, default={})
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at = Column(DateTime(timezone=True), onupdate=func.now(), index=True)

    order = relationship("Order", back_populates="customs")
    review_tasks = relationship("CustomsReviewTask", back_populates="declaration")


class CustomsReviewTask(Base):
    __tablename__ = "customs_review_tasks"

    id = Column(Integer, primary_key=True, autoincrement=True)
    declaration_id = Column(String(32), ForeignKey("customs_declarations.id"), index=True, nullable=False)
    order_id = Column(String(32), ForeignKey("orders.id"), index=True)

    task_type = Column(String(64), index=True)
    risk_level = Column(String(32), default="medium")
    reason = Column(String(512))
    missing_items = Column(JSON, default=[])
    risk_details = Column(JSON, default=[])

    assignee_id = Column(Integer, ForeignKey("users.id"), index=True)
    assignee_name = Column(String(128))
    status = Column(String(32), default="pending", index=True)
    priority = Column(Integer, default=5)

    started_at = Column(DateTime(timezone=True))
    completed_at = Column(DateTime(timezone=True))
    result = Column(String(64))
    resolution_notes = Column(Text)

    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    declaration = relationship("CustomsDeclaration", back_populates="review_tasks")
