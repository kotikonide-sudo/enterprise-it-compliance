from datetime import datetime
from typing import List, Literal, Optional
from pydantic import BaseModel, Field
from schemas.common import ORMModel

Severity = Literal['critical', 'high', 'medium', 'low']
AlertStatus = Literal['open', 'acknowledged', 'investigating', 'resolved', 'closed']


class AlertNoteCreate(BaseModel):
    note: str = Field(..., min_length=1)


class AlertNoteOut(ORMModel):
    id: int
    alert_id: int
    user_id: int
    username: Optional[str] = None
    note: str
    created_at: datetime


class AlertCreate(BaseModel):
    """Manual incident creation from the UI."""
    alert_type: str = "manual_incident"
    severity: Severity = 'medium'
    title: str = Field(..., min_length=1, max_length=300)
    description: Optional[str] = None
    endpoint_id: Optional[int] = None
    policy_id: Optional[int] = None
    assigned_to: Optional[int] = None


class AlertUpdate(BaseModel):
    status: Optional[AlertStatus] = None
    severity: Optional[Severity] = None
    assigned_to: Optional[int] = None
    is_muted: Optional[bool] = None
    resolution_notes: Optional[str] = None


class AlertOut(ORMModel):
    id: int
    alert_type: str
    severity: str
    title: str
    description: Optional[str] = None
    endpoint_id: Optional[int] = None
    computer_name: Optional[str] = None
    policy_id: Optional[int] = None
    status: str
    assigned_to: Optional[int] = None
    assignee_name: Optional[str] = None
    acknowledged_by: Optional[int] = None
    acknowledged_at: Optional[datetime] = None
    resolved_at: Optional[datetime] = None
    resolution_notes: Optional[str] = None
    is_muted: bool
    created_at: datetime
    updated_at: Optional[datetime] = None


class AlertDetailOut(AlertOut):
    notes: List[AlertNoteOut] = []


class AlertOverview(BaseModel):
    open: int
    acknowledged: int
    investigating: int
    resolved_7d: int
    by_severity: dict
    by_type: dict


class AlertResolve(BaseModel):
    resolution_notes: str = Field(..., min_length=1)


class BulkAlertAction(BaseModel):
    ids: List[int] = Field(..., min_length=1)
    action: Literal['acknowledge', 'resolve', 'close', 'mute', 'unmute']
    resolution_notes: Optional[str] = None


class EscalationRule(BaseModel):
    severity: Severity
    unacknowledged_minutes: int = Field(..., ge=1)
    notify_emails: List[str] = Field(default_factory=list)
    escalate_to_user_id: Optional[int] = None
