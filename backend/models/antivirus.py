from sqlalchemy import Column, Integer, String, Boolean, DateTime, ForeignKey, Enum
from sqlalchemy.orm import relationship
from database import Base
from datetime import datetime


class AntivirusStatus(Base):
    __tablename__ = "antivirus_status"

    id = Column(Integer, primary_key=True, autoincrement=True)
    endpoint_id = Column(Integer, ForeignKey("endpoints.id", ondelete="CASCADE"), unique=True, nullable=False)
    product_name = Column(String(200))
    product_version = Column(String(50))
    is_installed = Column(Boolean, default=False)
    real_time_protection = Column(Boolean, default=False)
    definition_version = Column(String(100))
    definition_date = Column(DateTime)
    last_scan_date = Column(DateTime)
    last_scan_type = Column(Enum('quick', 'full', 'custom', 'none'), default='none')
    threats_detected = Column(Integer, default=0)
    service_status = Column(Enum('running', 'stopped', 'disabled', 'unknown'), default='unknown')
    engine_version = Column(String(50))
    is_compliant = Column(Boolean, default=False)
    checked_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    endpoint = relationship("Endpoint", back_populates="antivirus")
