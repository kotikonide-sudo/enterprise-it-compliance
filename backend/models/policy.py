from sqlalchemy import Column, Integer, String, Boolean, DateTime, ForeignKey, Text, JSON, Enum
from sqlalchemy.orm import relationship
from database import Base
from datetime import datetime


class Policy(Base):
    __tablename__ = "policies"

    id = Column(Integer, primary_key=True, autoincrement=True)
    policy_id = Column(String(50), unique=True, nullable=False)
    name = Column(String(200), nullable=False)
    category = Column(Enum('usb', 'windows_update', 'security_patch', 'antivirus', 'firewall',
                           'bitlocker', 'software', 'account_security', 'screen_lock', 'custom'), nullable=False)
    description = Column(Text)
    settings = Column(JSON, default=dict)
    compliance_rules = Column(JSON, default=dict)
    priority = Column(Integer, default=100)
    enforcement_mode = Column(Enum('monitor', 'enforce', 'audit'), default='monitor')
    version = Column(Integer, default=1)
    is_enabled = Column(Boolean, default=True)
    created_by = Column(Integer, ForeignKey("users.id"))
    deployment_status = Column(Enum('draft', 'testing', 'pilot', 'deployed', 'retired'), default='draft')
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    creator = relationship("User", foreign_keys=[created_by])
    assignments = relationship("PolicyAssignment", back_populates="policy", cascade="all, delete-orphan")
    results = relationship("PolicyResult", back_populates="policy", cascade="all, delete-orphan")
    exceptions = relationship("PolicyException", back_populates="policy")


class PolicyAssignment(Base):
    __tablename__ = "policy_assignments"

    id = Column(Integer, primary_key=True, autoincrement=True)
    policy_id = Column(Integer, ForeignKey("policies.id", ondelete="CASCADE"), nullable=False)
    target_type = Column(Enum('endpoint', 'group', 'department', 'all'), nullable=False)
    target_id = Column(Integer)
    is_exclusion = Column(Boolean, default=False)
    assigned_by = Column(Integer, ForeignKey("users.id"))
    assigned_at = Column(DateTime, default=datetime.utcnow)

    policy = relationship("Policy", back_populates="assignments")
    assigner = relationship("User", foreign_keys=[assigned_by])


class PolicyResult(Base):
    __tablename__ = "policy_results"

    id = Column(Integer, primary_key=True, autoincrement=True)
    policy_id = Column(Integer, ForeignKey("policies.id", ondelete="CASCADE"), nullable=False)
    endpoint_id = Column(Integer, ForeignKey("endpoints.id", ondelete="CASCADE"), nullable=False)
    is_compliant = Column(Boolean, default=False)
    compliance_details = Column(JSON, default=dict)
    checked_at = Column(DateTime, default=datetime.utcnow)
    enforcement_status = Column(Enum('pending', 'applied', 'failed', 'not_applicable', 'verified'), default='pending')
    enforcement_message = Column(Text)
    previous_value = Column(Text)
    current_value = Column(Text)

    policy = relationship("Policy", back_populates="results")
    endpoint = relationship("Endpoint", back_populates="policy_results")


class PolicyException(Base):
    __tablename__ = "policy_exceptions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    policy_id = Column(Integer, ForeignKey("policies.id"), nullable=False)
    endpoint_id = Column(Integer, ForeignKey("endpoints.id"), nullable=False)
    reason = Column(Text, nullable=False)
    approved_by = Column(Integer, ForeignKey("users.id"))
    status = Column(Enum('pending', 'approved', 'rejected', 'expired'), default='pending')
    expires_at = Column(DateTime)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    policy = relationship("Policy", back_populates="exceptions")
    endpoint = relationship("Endpoint")
    approver = relationship("User", foreign_keys=[approved_by])
