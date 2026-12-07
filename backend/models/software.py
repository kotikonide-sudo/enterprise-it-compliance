from sqlalchemy import Column, Integer, String, Boolean, DateTime, ForeignKey, Date, Enum, BigInteger
from sqlalchemy.orm import relationship
from database import Base
from datetime import datetime


class SoftwareInventory(Base):
    __tablename__ = "software_inventory"

    id = Column(Integer, primary_key=True, autoincrement=True)
    endpoint_id = Column(Integer, ForeignKey("endpoints.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(300), nullable=False, index=True)
    version = Column(String(100))
    publisher = Column(String(200))
    install_date = Column(Date)
    install_location = Column(String(500))
    size_bytes = Column(BigInteger)
    is_system_component = Column(Boolean, default=False)
    uninstall_string = Column(String(500))
    detected_at = Column(DateTime, default=datetime.utcnow)

    endpoint = relationship("Endpoint", back_populates="software")


class SoftwareList(Base):
    __tablename__ = "software_lists"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(300), nullable=False)
    publisher = Column(String(200))
    list_type = Column(Enum('allow', 'block'), nullable=False)
    reason = Column(String(500))
    added_by = Column(Integer, ForeignKey("users.id"))
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    adder = relationship("User", foreign_keys=[added_by])
