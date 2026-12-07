from sqlalchemy import Column, Integer, String, Boolean, DateTime, ForeignKey, Numeric, JSON, BigInteger
from sqlalchemy.orm import relationship
from database import Base
from datetime import datetime


class ComplianceWeight(Base):
    __tablename__ = "compliance_weights"

    id = Column(Integer, primary_key=True, autoincrement=True)
    category = Column(String(50), unique=True, nullable=False)
    weight = Column(Numeric(5, 2), nullable=False, default=0)
    threshold = Column(Numeric(5, 2), nullable=False, default=80)
    is_enabled = Column(Boolean, default=True)
    updated_by = Column(Integer, ForeignKey("users.id"))
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class ComplianceHistory(Base):
    __tablename__ = "compliance_history"

    id = Column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True)
    endpoint_id = Column(Integer, ForeignKey("endpoints.id", ondelete="CASCADE"), nullable=False)
    overall_score = Column(Numeric(5, 2))
    category_scores = Column(JSON, default=dict)
    recorded_at = Column(DateTime, default=datetime.utcnow, index=True)

    endpoint = relationship("Endpoint", back_populates="compliance_history")
