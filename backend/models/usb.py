from sqlalchemy import Column, Integer, String, Boolean, DateTime, ForeignKey, Enum, JSON
from sqlalchemy.orm import relationship
from database import Base
from datetime import datetime


class USBEvent(Base):
    __tablename__ = "usb_events"

    id = Column(Integer, primary_key=True, autoincrement=True)
    endpoint_id = Column(Integer, ForeignKey("endpoints.id", ondelete="CASCADE"), nullable=False, index=True)
    device_id = Column(String(255))
    device_name = Column(String(255))
    device_type = Column(Enum('storage', 'hid', 'printer', 'network', 'other'), default='storage')
    manufacturer = Column(String(200))
    serial_number = Column(String(200))
    vendor_id = Column(String(10))
    product_id = Column(String(10))
    action = Column(Enum('connected', 'disconnected', 'blocked', 'allowed'), default='connected')
    is_authorized = Column(Boolean, default=False)
    user_name = Column(String(100))
    event_time = Column(DateTime, default=datetime.utcnow, index=True)

    endpoint = relationship("Endpoint", back_populates="usb_events")


class USBAllowlist(Base):
    __tablename__ = "usb_allowlist"

    id = Column(Integer, primary_key=True, autoincrement=True)
    device_id = Column(String(255))
    vendor_id = Column(String(10))
    product_id = Column(String(10))
    serial_number = Column(String(200))
    description = Column(String(255))
    allowed_departments = Column(JSON, default=list)
    access_level = Column(Enum('full', 'read_only', 'blocked'), default='full')
    approved_by = Column(Integer, ForeignKey("users.id"))
    expires_at = Column(DateTime)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    approver = relationship("User", foreign_keys=[approved_by])
