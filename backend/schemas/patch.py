from datetime import date, datetime
from typing import List, Literal, Optional
from pydantic import BaseModel, Field, model_validator
from schemas.common import ORMModel


class PatchBase(BaseModel):
    patch_id: str = Field(..., max_length=50)
    title: str = Field(..., max_length=500)
    description: Optional[str] = None
    kb_article: Optional[str] = None
    severity: Literal['critical', 'high', 'medium', 'low'] = 'medium'
    release_date: Optional[date] = None
    affected_products: Optional[str] = None
    cve_ids: List[str] = Field(default_factory=list)
    is_superseded: bool = False


class PatchCreate(PatchBase):
    pass


class PatchOut(ORMModel, PatchBase):
    id: int
    created_at: Optional[datetime] = None
    missing_count: int = 0
    installed_count: int = 0
    failed_count: int = 0


class EndpointPatchOut(ORMModel):
    id: int
    endpoint_id: int
    computer_name: Optional[str] = None
    patch_id: int
    patch_identifier: Optional[str] = None
    title: Optional[str] = None
    severity: Optional[str] = None
    status: str
    installed_date: Optional[datetime] = None
    failure_reason: Optional[str] = None
    detected_at: Optional[datetime] = None


class PatchOverview(BaseModel):
    total_patches: int
    critical_missing: int
    high_missing: int
    vulnerable_endpoints: int
    fully_patched_endpoints: int
    failed_installs: int
    by_severity: dict


class VulnerableEndpoint(BaseModel):
    endpoint_id: int
    computer_name: str
    missing_critical: int
    missing_high: int
    missing_total: int
    compliance_score: float


class PatchDeployRequest(BaseModel):
    patch_ids: List[int] = Field(..., min_length=1)
    endpoint_ids: Optional[List[int]] = None
    group_id: Optional[int] = None
    allow_reboot: bool = False

    @model_validator(mode="after")
    def target_required(self):
        if not self.endpoint_ids and self.group_id is None:
            raise ValueError("Provide endpoint_ids or group_id")
        return self
