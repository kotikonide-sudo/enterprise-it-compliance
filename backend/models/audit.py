from sqlalchemy import Column, Integer, String, DateTime, Text, Enum, JSON, BigInteger
from database import Base
from datetime import datetime


class AuditLog(Base):
    __tablename__ = "audit_logs"

    # BigInteger on MySQL, plain INTEGER elsewhere so SQLite autoincrement works in tests
    id = Column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True)
    timestamp = Column(DateTime, default=datetime.utcnow, index=True)
    user_id = Column(Integer, index=True)
    username = Column(String(100))
    action = Column(String(100), nullable=False, index=True)
    resource_type = Column(String(100))
    resource_id = Column(String(100))
    previous_value = Column(JSON)
    new_value = Column(JSON)
    result = Column(Enum('success', 'failure', 'error'), default='success')
    source_ip = Column(String(45))
    user_agent = Column(String(500))
    details = Column(Text)
