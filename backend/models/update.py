from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Text, Enum
from sqlalchemy.orm import relationship
from database import Base
from datetime import datetime


class UpdateInventory(Base):
    __tablename__ = "update_inventory"

    id = Column(Integer, primary_key=True, autoincrement=True)
    endpoint_id = Column(Integer, ForeignKey("endpoints.id", ondelete="CASCADE"), nullable=False)
    update_id = Column(String(100), nullable=False)
    title = Column(String(500))
    description = Column(Text)
    kb_article = Column(String(20))
    classification = Column(Enum('security', 'critical', 'feature', 'driver', 'definition', 'other'), default='other')
    severity = Column(Enum('critical', 'important', 'moderate', 'low', 'unspecified'), default='unspecified')
    status = Column(Enum('installed', 'pending', 'failed', 'not_applicable', 'awaiting_reboot', 'downloading'), default='pending')
    install_date = Column(DateTime)
    failure_reason = Column(Text)
    detected_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    endpoint = relationship("Endpoint", back_populates="updates")
