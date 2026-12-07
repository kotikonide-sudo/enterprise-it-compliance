from datetime import datetime
from typing import Optional
from pydantic import BaseModel
from schemas.common import ORMModel


class FirewallOut(ORMModel):
    id: int
    endpoint_id: int
    computer_name: Optional[str] = None
    domain_profile_enabled: bool
    private_profile_enabled: bool
    public_profile_enabled: bool
    domain_inbound_action: Optional[str] = None
    private_inbound_action: Optional[str] = None
    public_inbound_action: Optional[str] = None
    is_compliant: bool
    checked_at: Optional[datetime] = None


class FirewallOverview(BaseModel):
    total_reporting: int
    fully_enabled: int
    partially_enabled: int
    disabled: int
    compliant: int
    non_compliant: int
    profile_disabled_counts: dict
