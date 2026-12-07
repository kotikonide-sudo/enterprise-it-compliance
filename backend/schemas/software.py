from datetime import date, datetime
from typing import Literal, Optional
from pydantic import BaseModel, Field
from schemas.common import ORMModel


class SoftwareOut(ORMModel):
    id: int
    endpoint_id: int
    computer_name: Optional[str] = None
    name: str
    version: Optional[str] = None
    publisher: Optional[str] = None
    install_date: Optional[date] = None
    install_location: Optional[str] = None
    size_bytes: Optional[int] = None
    is_system_component: bool
    detected_at: Optional[datetime] = None


class SoftwareAggregate(BaseModel):
    name: str
    publisher: Optional[str]
    install_count: int
    versions: list
    list_status: Optional[str] = None


class SoftwareListBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=300)
    publisher: Optional[str] = None
    list_type: Literal['allow', 'block']
    reason: Optional[str] = None
    is_active: bool = True


class SoftwareListCreate(SoftwareListBase):
    pass


class SoftwareListOut(ORMModel, SoftwareListBase):
    id: int
    added_by: Optional[int] = None
    created_at: Optional[datetime] = None
    violation_count: int = 0


class SoftwareOverview(BaseModel):
    unique_titles: int
    total_installs: int
    blocked_installs: int
    endpoints_with_blocked: int
    top_titles: list
