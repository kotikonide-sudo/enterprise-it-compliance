from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel


class DirectoryComputerOut(BaseModel):
    id: int
    name: str
    dns_hostname: Optional[str] = None
    ou: Optional[str] = None
    distinguished_name: Optional[str] = None
    operating_system: Optional[str] = None
    os_version: Optional[str] = None
    enabled: bool
    last_logon: Optional[datetime] = None
    when_created: Optional[datetime] = None
    description: Optional[str] = None
    coverage: str  # managed | missing_agent | stale | disabled
    endpoint_id: Optional[int] = None
    endpoint_status: Optional[str] = None
    compliance_score: Optional[float] = None
    last_checkin: Optional[datetime] = None
    last_seen: Optional[datetime] = None


class DirectorySource(BaseModel):
    id: int
    name: str
    is_enabled: bool
    status: str
    last_sync: Optional[datetime] = None
    error_message: Optional[str] = None


class DirectorySummary(BaseModel):
    total: int
    managed: int
    missing_agent: int
    stale: int
    disabled: int
    agents_not_in_directory: int
    coverage_percent: Optional[float] = None
    stale_days: int
    sources: List[DirectorySource]


class AgentNotInDirectory(BaseModel):
    id: int
    computer_name: str
    domain_name: Optional[str] = None
    status: Optional[str] = None
    last_checkin: Optional[datetime] = None
    operating_system: Optional[str] = None


class DirectorySyncResult(BaseModel):
    success: bool
    message: str
    total: int = 0
    added: int = 0
    removed: int = 0
    linked: int = 0
    skipped: int = 0
