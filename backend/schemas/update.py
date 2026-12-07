from datetime import datetime, time
from typing import List, Optional
from pydantic import BaseModel, Field, model_validator
from schemas.common import ORMModel


class UpdateOut(ORMModel):
    id: int
    endpoint_id: int
    computer_name: Optional[str] = None
    update_id: str
    title: Optional[str] = None
    description: Optional[str] = None
    kb_article: Optional[str] = None
    classification: str
    severity: str
    status: str
    install_date: Optional[datetime] = None
    failure_reason: Optional[str] = None
    detected_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class UpdateAggregate(BaseModel):
    update_id: str
    kb_article: Optional[str]
    title: Optional[str]
    classification: str
    severity: str
    installed: int
    pending: int
    failed: int
    awaiting_reboot: int


class UpdateOverview(BaseModel):
    total_endpoints: int
    fully_updated: int
    pending_updates: int
    failed_updates: int
    awaiting_reboot: int
    by_classification: dict
    by_severity: dict


class UpdateDeployRequest(BaseModel):
    update_ids: List[str] = Field(..., min_length=1)
    endpoint_ids: Optional[List[int]] = None
    group_id: Optional[int] = None
    allow_reboot: bool = False
    respect_maintenance_window: bool = True

    @model_validator(mode="after")
    def target_required(self):
        if not self.endpoint_ids and self.group_id is None:
            raise ValueError("Provide endpoint_ids or group_id")
        return self


class MaintenanceWindowBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    description: Optional[str] = None
    target_group_id: Optional[int] = None
    day_of_week: Optional[int] = Field(None, ge=0, le=6)
    start_time: time
    end_time: time
    allow_reboot: bool = False
    is_enabled: bool = True


class MaintenanceWindowCreate(MaintenanceWindowBase):
    pass


class MaintenanceWindowOut(ORMModel, MaintenanceWindowBase):
    id: int
    created_at: Optional[datetime] = None
