from sqlalchemy import Column, Integer, String, Boolean, DateTime, ForeignKey, Text, Date, Enum, JSON
from sqlalchemy.orm import relationship
from database import Base
from datetime import datetime


class PatchInventory(Base):
    __tablename__ = "patch_inventory"

    id = Column(Integer, primary_key=True, autoincrement=True)
    patch_id = Column(String(50), unique=True, nullable=False)
    title = Column(String(500), nullable=False)
    description = Column(Text)
    kb_article = Column(String(20))
    severity = Column(Enum('critical', 'high', 'medium', 'low'), default='medium')
    release_date = Column(Date)
    affected_products = Column(Text)
    cve_ids = Column(JSON, default=list)
    is_superseded = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    endpoint_patches = relationship("EndpointPatch", back_populates="patch")


class EndpointPatch(Base):
    __tablename__ = "endpoint_patches"

    id = Column(Integer, primary_key=True, autoincrement=True)
    endpoint_id = Column(Integer, ForeignKey("endpoints.id", ondelete="CASCADE"), nullable=False)
    patch_id = Column(Integer, ForeignKey("patch_inventory.id", ondelete="CASCADE"), nullable=False)
    status = Column(Enum('missing', 'installed', 'failed', 'not_applicable', 'pending'), default='missing')
    installed_date = Column(DateTime)
    failure_reason = Column(Text)
    detected_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    patch = relationship("PatchInventory", back_populates="endpoint_patches")
    endpoint = relationship("Endpoint")
