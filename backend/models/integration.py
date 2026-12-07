from sqlalchemy import Column, Integer, String, Boolean, DateTime, Text, Enum, JSON
from database import Base
from datetime import datetime


class Integration(Base):
    __tablename__ = "integrations"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(100), unique=True, nullable=False)
    integration_type = Column(Enum('active_directory', 'wsus', 'defender', 'intune', 'email', 'syslog', 'custom'),
                              nullable=False)
    config = Column(JSON, default=dict)
    is_enabled = Column(Boolean, default=False)
    status = Column(Enum('connected', 'disconnected', 'error', 'not_configured'), default='not_configured')
    last_sync = Column(DateTime)
    error_message = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
