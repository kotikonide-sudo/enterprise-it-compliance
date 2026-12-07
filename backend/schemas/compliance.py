from datetime import datetime
from decimal import Decimal
from typing import Dict, List, Optional
from pydantic import BaseModel, Field
from schemas.common import ORMModel


class ComplianceWeightOut(ORMModel):
    id: int
    category: str
    weight: Decimal
    threshold: Decimal
    is_enabled: bool


class ComplianceWeightUpdate(BaseModel):
    category: str
    weight: Decimal = Field(..., ge=0, le=100)
    threshold: Decimal = Field(..., ge=0, le=100)
    is_enabled: bool = True


class ComplianceHistoryOut(ORMModel):
    id: int
    endpoint_id: int
    overall_score: Decimal
    category_scores: dict
    recorded_at: datetime


class TrendPoint(BaseModel):
    date: str
    average_score: float
    compliant: int
    non_compliant: int


class DepartmentCompliance(BaseModel):
    department_id: Optional[int]
    department_name: str
    endpoint_count: int
    average_score: float
    compliant: int
    non_compliant: int


class DashboardSummary(BaseModel):
    endpoints: Dict[str, int]
    average_compliance: float
    compliance_threshold: float
    security: Dict[str, int]
    alerts: Dict[str, int]
    category_compliance: Dict[str, float]
    generated_at: datetime


class PolicyViolationSummary(BaseModel):
    policy_id: int
    policy_name: str
    category: str
    violations: int


class RecentCheckin(BaseModel):
    endpoint_id: int
    computer_name: str
    last_checkin: Optional[datetime]
    status: str
    compliance_score: float


class ComplianceBreakdown(BaseModel):
    endpoint_id: int
    overall_score: float
    category_scores: Dict[str, Optional[float]]
    failing_categories: List[str]
