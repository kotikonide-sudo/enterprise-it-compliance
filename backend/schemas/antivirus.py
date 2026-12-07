from datetime import datetime
from typing import Optional
from pydantic import BaseModel
from schemas.common import ORMModel


class AntivirusOut(ORMModel):
    id: int
    endpoint_id: int
    computer_name: Optional[str] = None
    product_name: Optional[str] = None
    product_version: Optional[str] = None
    is_installed: bool
    real_time_protection: bool
    definition_version: Optional[str] = None
    definition_date: Optional[datetime] = None
    definition_age_days: Optional[int] = None
    last_scan_date: Optional[datetime] = None
    last_scan_type: str
    threats_detected: int
    service_status: str
    engine_version: Optional[str] = None
    is_compliant: bool
    checked_at: Optional[datetime] = None


class AntivirusOverview(BaseModel):
    total_reporting: int
    protected: int
    unprotected: int
    realtime_disabled: int
    outdated_definitions: int
    no_recent_scan: int
    threats_detected: int
    by_product: dict


class ScanRequest(BaseModel):
    scan_type: str = "quick"
