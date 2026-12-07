from datetime import datetime
from typing import Literal, Optional
from pydantic import BaseModel, Field
from schemas.common import ORMModel

IntegrationType = Literal['active_directory', 'wsus', 'defender', 'intune', 'email', 'syslog', 'custom']


class IntegrationBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    integration_type: IntegrationType
    config: dict = Field(default_factory=dict)
    is_enabled: bool = False


class IntegrationCreate(IntegrationBase):
    pass


class IntegrationUpdate(BaseModel):
    name: Optional[str] = None
    config: Optional[dict] = None
    is_enabled: Optional[bool] = None


class IntegrationOut(ORMModel):
    id: int
    name: str
    integration_type: str
    config: dict  # secrets are masked by the service before returning
    is_enabled: bool
    status: str
    last_sync: Optional[datetime] = None
    error_message: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class IntegrationTestResult(BaseModel):
    success: bool
    status: str
    message: str
