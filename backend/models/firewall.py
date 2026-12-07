from sqlalchemy import Column, Integer, String, Boolean, DateTime, ForeignKey
from sqlalchemy.orm import relationship
from database import Base
from datetime import datetime


class FirewallStatus(Base):
    __tablename__ = "firewall_status"

    id = Column(Integer, primary_key=True, autoincrement=True)
    endpoint_id = Column(Integer, ForeignKey("endpoints.id", ondelete="CASCADE"), unique=True, nullable=False)
    domain_profile_enabled = Column(Boolean, default=False)
    private_profile_enabled = Column(Boolean, default=False)
    public_profile_enabled = Column(Boolean, default=False)
    domain_inbound_action = Column(String(20))
    private_inbound_action = Column(String(20))
    public_inbound_action = Column(String(20))
    is_compliant = Column(Boolean, default=False)
    checked_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    endpoint = relationship("Endpoint", back_populates="firewall")
