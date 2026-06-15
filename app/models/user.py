from sqlalchemy import Column, String, Integer, DateTime, Boolean, Enum
from sqlalchemy.sql import func
from app.core.database import Base
from app.schemas.common import TransportMode


class UserRole(str):
    SHIPPER = "shipper"
    CARRIER = "carrier"
    DISPATCHER = "dispatcher"
    STATION_STAFF = "station_staff"
    CUSTOMS_OFFICER = "customs_officer"
    ADMIN = "admin"


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    username = Column(String(64), unique=True, index=True, nullable=False)
    email = Column(String(128), unique=True, index=True, nullable=False)
    phone = Column(String(20), index=True)
    hashed_password = Column(String(256), nullable=False)
    full_name = Column(String(128))
    company = Column(String(256))
    role = Column(String(32), nullable=False, index=True)
    is_active = Column(Boolean, default=True)
    station_id = Column(Integer, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
