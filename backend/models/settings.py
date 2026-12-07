from sqlalchemy import Column, Integer, String, Boolean, DateTime, ForeignKey, Text, Enum, JSON, Time, SmallInteger
from sqlalchemy.orm import relationship
from database import Base
from datetime import datetime
from models.compliance import ComplianceWeight, ComplianceHistory  # noqa: F401  re-exported for models/__init__


class Department(Base):
    __tablename__ = "departments"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(100), unique=True, nullable=False)
    description = Column(String(255))
    manager_name = Column(String(200))
    manager_email = Column(String(255))
    parent_id = Column(Integer, ForeignKey("departments.id"))
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    parent = relationship("Department", remote_side=[id])


class SystemSetting(Base):
    __tablename__ = "system_settings"

    id = Column(Integer, primary_key=True, autoincrement=True)
    setting_key = Column(String(100), unique=True, nullable=False)
    setting_value = Column(JSON, nullable=False)
    category = Column(String(50))
    description = Column(String(255))
    updated_by = Column(Integer, ForeignKey("users.id"))
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class AgentVersion(Base):
    __tablename__ = "agent_versions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    version = Column(String(20), unique=True, nullable=False)
    download_url = Column(String(500))
    release_notes = Column(Text)
    is_current = Column(Boolean, default=False)
    is_mandatory = Column(Boolean, default=False)
    released_at = Column(DateTime, default=datetime.utcnow)


class ScheduledReport(Base):
    __tablename__ = "scheduled_reports"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(200), nullable=False)
    report_type = Column(String(50), nullable=False)
    parameters = Column(JSON, default=dict)
    schedule_cron = Column(String(100), nullable=False)
    output_format = Column(Enum('pdf', 'excel', 'csv'), default='pdf')
    recipients = Column(JSON, default=list)
    is_enabled = Column(Boolean, default=True)
    last_run = Column(DateTime)
    next_run = Column(DateTime)
    created_by = Column(Integer, ForeignKey("users.id"))
    created_at = Column(DateTime, default=datetime.utcnow)


class MaintenanceWindow(Base):
    __tablename__ = "maintenance_windows"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(200), nullable=False)
    description = Column(String(500))
    target_group_id = Column(Integer, ForeignKey("endpoint_groups.id"))
    day_of_week = Column(SmallInteger)
    start_time = Column(Time, nullable=False)
    end_time = Column(Time, nullable=False)
    allow_reboot = Column(Boolean, default=False)
    is_enabled = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    target_group = relationship("EndpointGroup")
