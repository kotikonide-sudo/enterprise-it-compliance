from datetime import datetime
from typing import Any, List, Literal, Optional
from pydantic import BaseModel, Field
from schemas.common import ORMModel


class SystemSettingOut(ORMModel):
    id: int
    setting_key: str
    setting_value: Any
    category: Optional[str] = None
    description: Optional[str] = None
    updated_at: Optional[datetime] = None


class SystemSettingUpdate(BaseModel):
    setting_value: Any


class SettingsBulkUpdate(BaseModel):
    settings: dict


class AgentVersionBase(BaseModel):
    version: str = Field(..., max_length=20)
    download_url: Optional[str] = None
    release_notes: Optional[str] = None
    is_current: bool = False
    is_mandatory: bool = False


class AgentVersionCreate(AgentVersionBase):
    pass


class AgentVersionOut(ORMModel, AgentVersionBase):
    id: int
    released_at: Optional[datetime] = None


class ScheduledReportBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    report_type: Literal['compliance', 'security', 'patches', 'usb', 'software', 'alerts', 'endpoints']
    parameters: dict = Field(default_factory=dict)
    schedule_cron: str = Field(..., description="5-field cron expression")
    output_format: Literal['pdf', 'excel', 'csv'] = 'pdf'
    recipients: List[str] = Field(default_factory=list)
    is_enabled: bool = True


class ScheduledReportCreate(ScheduledReportBase):
    pass


class ScheduledReportOut(ORMModel, ScheduledReportBase):
    id: int
    last_run: Optional[datetime] = None
    next_run: Optional[datetime] = None
    created_by: Optional[int] = None
    created_at: Optional[datetime] = None


class SystemInfo(BaseModel):
    version: str
    environment: str
    database: str
    python_version: str
    uptime_seconds: int
    endpoint_count: int
    user_count: int
    policy_count: int
    current_agent_version: Optional[str]
