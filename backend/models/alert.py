from sqlalchemy import Column, Integer, String, Boolean, DateTime, ForeignKey, Text, Enum
from sqlalchemy.orm import relationship
from database import Base
from datetime import datetime


class Alert(Base):
    __tablename__ = "alerts"

    id = Column(Integer, primary_key=True, autoincrement=True)
    alert_type = Column(String(100), nullable=False)
    severity = Column(Enum('critical', 'high', 'medium', 'low'), default='medium', index=True)
    title = Column(String(300), nullable=False)
    description = Column(Text)
    endpoint_id = Column(Integer, ForeignKey("endpoints.id"))
    policy_id = Column(Integer, ForeignKey("policies.id"))
    status = Column(Enum('open', 'acknowledged', 'investigating', 'resolved', 'closed'), default='open', index=True)
    assigned_to = Column(Integer, ForeignKey("users.id"))
    acknowledged_by = Column(Integer, ForeignKey("users.id"))
    acknowledged_at = Column(DateTime)
    resolved_at = Column(DateTime)
    resolution_notes = Column(Text)
    is_muted = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow, index=True)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    endpoint = relationship("Endpoint")
    policy = relationship("Policy")
    assignee = relationship("User", foreign_keys=[assigned_to])
    acknowledger = relationship("User", foreign_keys=[acknowledged_by])
    notes = relationship("AlertNote", back_populates="alert", cascade="all, delete-orphan",
                         order_by="AlertNote.created_at")


class AlertNote(Base):
    __tablename__ = "alert_notes"

    id = Column(Integer, primary_key=True, autoincrement=True)
    alert_id = Column(Integer, ForeignKey("alerts.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    note = Column(Text, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    alert = relationship("Alert", back_populates="notes")
    user = relationship("User")
