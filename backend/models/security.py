from sqlalchemy import Column, Integer, String, Boolean, DateTime, ForeignKey, Enum, JSON
from sqlalchemy.orm import relationship
from database import Base
from datetime import datetime


class DeviceSecurity(Base):
    __tablename__ = "device_security"

    id = Column(Integer, primary_key=True, autoincrement=True)
    endpoint_id = Column(Integer, ForeignKey("endpoints.id", ondelete="CASCADE"), unique=True, nullable=False)
    bitlocker_status = Column(Enum('encrypted', 'encrypting', 'decrypted', 'suspended', 'unknown'), default='unknown')
    bitlocker_percentage = Column(Integer, default=0)
    encryption_method = Column(String(50))
    tpm_present = Column(Boolean, default=False)
    tpm_version = Column(String(20))
    tpm_enabled = Column(Boolean, default=False)
    secure_boot_enabled = Column(Boolean, default=False)
    uefi_enabled = Column(Boolean, default=False)
    local_admin_accounts = Column(JSON, default=list)
    laps_configured = Column(Boolean, default=False)
    laps_password_expiry = Column(DateTime)
    screen_lock_timeout = Column(Integer, default=0)
    is_compliant = Column(Boolean, default=False)
    checked_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    endpoint = relationship("Endpoint", back_populates="device_security")
