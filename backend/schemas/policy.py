from datetime import datetime
from typing import List, Literal, Optional
from pydantic import BaseModel, Field
from schemas.common import ORMModel

PolicyCategory = Literal['usb', 'windows_update', 'security_patch', 'antivirus', 'firewall',
                         'bitlocker', 'software', 'account_security', 'screen_lock', 'custom']
EnforcementMode = Literal['monitor', 'enforce', 'audit']
DeploymentStatus = Literal['draft', 'testing', 'pilot', 'deployed', 'retired']
TargetType = Literal['endpoint', 'group', 'department', 'all']


class PolicyBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    category: PolicyCategory
    description: Optional[str] = None
    settings: dict = Field(default_factory=dict)
    compliance_rules: dict = Field(default_factory=dict)
    priority: int = Field(100, ge=1, le=1000)
    enforcement_mode: EnforcementMode = 'monitor'
    is_enabled: bool = True


class PolicyCreate(PolicyBase):
    policy_id: Optional[str] = None


class PolicyUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    settings: Optional[dict] = None
    compliance_rules: Optional[dict] = None
    priority: Optional[int] = Field(None, ge=1, le=1000)
    enforcement_mode: Optional[EnforcementMode] = None
    is_enabled: Optional[bool] = None


class PolicyAssignmentCreate(BaseModel):
    target_type: TargetType
    target_id: Optional[int] = None
    is_exclusion: bool = False


class PolicyAssignmentOut(ORMModel):
    id: int
    policy_id: int
    target_type: str
    target_id: Optional[int] = None
    target_name: Optional[str] = None
    is_exclusion: bool
    assigned_at: Optional[datetime] = None


class PolicyOut(ORMModel):
    id: int
    policy_id: str
    name: str
    category: str
    description: Optional[str] = None
    settings: dict
    compliance_rules: dict
    priority: int
    enforcement_mode: str
    version: int
    is_enabled: bool
    deployment_status: str
    created_by: Optional[int] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class PolicyDetailOut(PolicyOut):
    assignments: List[PolicyAssignmentOut] = []
    compliant_count: int = 0
    non_compliant_count: int = 0
    target_endpoint_count: int = 0


class PolicyDeployRequest(BaseModel):
    deployment_status: DeploymentStatus


class PolicyResultOut(ORMModel):
    id: int
    policy_id: int
    endpoint_id: int
    computer_name: Optional[str] = None
    policy_name: Optional[str] = None
    category: Optional[str] = None
    is_compliant: bool
    compliance_details: Optional[dict] = None
    checked_at: Optional[datetime] = None
    enforcement_status: str
    enforcement_message: Optional[str] = None
    previous_value: Optional[str] = None
    current_value: Optional[str] = None


class PolicyExceptionCreate(BaseModel):
    endpoint_id: int
    reason: str = Field(..., min_length=5)
    expires_at: Optional[datetime] = None


class PolicyExceptionOut(ORMModel):
    id: int
    policy_id: int
    endpoint_id: int
    reason: str
    approved_by: Optional[int] = None
    status: str
    expires_at: Optional[datetime] = None
    created_at: Optional[datetime] = None


class PolicyExceptionDecision(BaseModel):
    approve: bool
