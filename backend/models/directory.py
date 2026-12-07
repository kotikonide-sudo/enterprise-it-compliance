from sqlalchemy import Column, Integer, String, Boolean, DateTime, ForeignKey, UniqueConstraint
from sqlalchemy.orm import relationship
from database import Base
from datetime import datetime


class DirectoryComputer(Base):
    """Mirror of a computer account in Active Directory, linked to its endpoint once an agent reports in."""
    __tablename__ = "directory_computers"
    __table_args__ = (UniqueConstraint("integration_id", "object_guid", name="uq_directory_computer_guid"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    integration_id = Column(Integer, ForeignKey("integrations.id", ondelete="CASCADE"), nullable=False, index=True)
    object_guid = Column(String(36), nullable=False)
    name = Column(String(100), nullable=False, index=True)
    dns_hostname = Column(String(255))
    distinguished_name = Column(String(500))
    ou = Column(String(500))
    operating_system = Column(String(100))
    os_version = Column(String(50))
    enabled = Column(Boolean, default=True)
    last_logon = Column(DateTime)
    when_created = Column(DateTime)
    description = Column(String(255))
    endpoint_id = Column(Integer, ForeignKey("endpoints.id", ondelete="SET NULL"), index=True)
    first_seen = Column(DateTime, default=datetime.utcnow)
    last_seen = Column(DateTime)

    endpoint = relationship("Endpoint")
