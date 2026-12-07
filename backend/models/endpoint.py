from sqlalchemy import Column, Integer, String, Boolean, DateTime, ForeignKey, Numeric, Enum, JSON, Text
from sqlalchemy.orm import relationship
from database import Base
from datetime import datetime


class Endpoint(Base):
    __tablename__ = "endpoints"

    id = Column(Integer, primary_key=True, autoincrement=True)
    computer_name = Column(String(100), nullable=False)
    asset_tag = Column(String(50), unique=True)
    serial_number = Column(String(100))
    manufacturer = Column(String(100))
    model = Column(String(100))
    operating_system = Column(String(100))
    windows_edition = Column(String(50))
    windows_build = Column(String(50))
    ip_address = Column(String(45))
    mac_address = Column(String(17))
    domain_name = Column(String(100))
    logged_in_user = Column(String(100))
    department_id = Column(Integer, ForeignKey("departments.id"))
    location = Column(String(200))
    last_checkin = Column(DateTime)
    agent_version = Column(String(20))
    agent_id = Column(String(100), unique=True)
    status = Column(Enum('online', 'offline', 'maintenance', 'decommissioned'), default='offline')
    compliance_score = Column(Numeric(5, 2), default=0)
    is_registered = Column(Boolean, default=True)
    registration_date = Column(DateTime, default=datetime.utcnow)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    department = relationship("Department", backref="endpoints")
    antivirus = relationship("AntivirusStatus", uselist=False, back_populates="endpoint")
    firewall = relationship("FirewallStatus", uselist=False, back_populates="endpoint")
    device_security = relationship("DeviceSecurity", uselist=False, back_populates="endpoint")
    group_memberships = relationship("EndpointGroupMember", back_populates="endpoint")
    policy_results = relationship("PolicyResult", back_populates="endpoint")
    updates = relationship("UpdateInventory", back_populates="endpoint")
    usb_events = relationship("USBEvent", back_populates="endpoint")
    software = relationship("SoftwareInventory", back_populates="endpoint")
    compliance_history = relationship("ComplianceHistory", back_populates="endpoint")


class AgentCommand(Base):
    __tablename__ = "agent_commands"

    id = Column(Integer, primary_key=True, autoincrement=True)
    endpoint_id = Column(Integer, ForeignKey("endpoints.id", ondelete="CASCADE"), nullable=False)
    command_type = Column(String(50), nullable=False)
    parameters = Column(JSON, default=dict)
    status = Column(Enum('pending', 'delivered', 'completed', 'failed', 'cancelled', 'expired'), default='pending')
    result_message = Column(Text)
    created_by = Column(Integer, ForeignKey("users.id"))
    created_at = Column(DateTime, default=datetime.utcnow)
    delivered_at = Column(DateTime)
    completed_at = Column(DateTime)
    expires_at = Column(DateTime)

    endpoint = relationship("Endpoint")
