from datetime import datetime
from decimal import Decimal
from typing import List, Literal, Optional
from pydantic import BaseModel, Field
from schemas.common import ORMModel

EndpointStatus = Literal['online', 'offline', 'maintenance', 'decommissioned']


class EndpointBase(BaseModel):
    computer_name: str = Field(..., min_length=1, max_length=100)
    asset_tag: Optional[str] = None
    serial_number: Optional[str] = None
    manufacturer: Optional[str] = None
    model: Optional[str] = None
    operating_system: Optional[str] = None
    windows_edition: Optional[str] = None
    windows_build: Optional[str] = None
    ip_address: Optional[str] = None
    mac_address: Optional[str] = None
    domain_name: Optional[str] = None
    logged_in_user: Optional[str] = None
    department_id: Optional[int] = None
    location: Optional[str] = None


class EndpointCreate(EndpointBase):
    pass


class EndpointUpdate(BaseModel):
    computer_name: Optional[str] = None
    asset_tag: Optional[str] = None
    department_id: Optional[int] = None
    location: Optional[str] = None
    status: Optional[EndpointStatus] = None


class DepartmentRef(ORMModel):
    id: int
    name: str


class EndpointOut(ORMModel):
    id: int
    computer_name: str
    asset_tag: Optional[str] = None
    serial_number: Optional[str] = None
    manufacturer: Optional[str] = None
    model: Optional[str] = None
    operating_system: Optional[str] = None
    windows_edition: Optional[str] = None
    windows_build: Optional[str] = None
    ip_address: Optional[str] = None
    mac_address: Optional[str] = None
    domain_name: Optional[str] = None
    logged_in_user: Optional[str] = None
    department_id: Optional[int] = None
    department: Optional[DepartmentRef] = None
    location: Optional[str] = None
    last_checkin: Optional[datetime] = None
    agent_version: Optional[str] = None
    agent_id: Optional[str] = None
    status: str
    compliance_score: Decimal
    is_registered: bool
    registration_date: Optional[datetime] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class EndpointSummary(BaseModel):
    endpoint: EndpointOut
    antivirus: Optional[dict] = None
    firewall: Optional[dict] = None
    security: Optional[dict] = None
    groups: List[dict] = []
    pending_updates: int = 0
    missing_patches: int = 0
    open_alerts: int = 0
    category_scores: dict = {}


class BulkImportResult(BaseModel):
    created: int
    updated: int
    errors: List[str]


class EndpointStatsOut(BaseModel):
    total: int
    online: int
    offline: int
    maintenance: int
    decommissioned: int
    compliant: int
    non_compliant: int
    average_score: float
