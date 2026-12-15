from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel
from schemas.common import ORMModel


class DeviceSecurityOut(ORMModel):
    id: int
    endpoint_id: int
    computer_name: Optional[str] = None
    bitlocker_status: str
    bitlocker_percentage: int
    encryption_method: Optional[str] = None
    tpm_present: Optional[bool] = None
    tpm_version: Optional[str] = None
    tpm_enabled: Optional[bool] = None
    secure_boot_enabled: Optional[bool] = None
    uefi_enabled: Optional[bool] = None
    local_admin_accounts: List[str] = []
    laps_configured: Optional[bool] = None
    laps_password_expiry: Optional[datetime] = None
    screen_lock_timeout: int
    bitlocker_exempt: bool = False
    is_compliant: bool
    checked_at: Optional[datetime] = None


class SecurityOverview(BaseModel):
    total_reporting: int
    encrypted: int
    encrypting: int
    not_encrypted: int
    suspended: int
    tpm_ready: int
    secure_boot: int
    laps_configured: int
    excessive_admins: int
    screen_lock_compliant: int
    bitlocker_exempt: int = 0
    bitlocker_not_required: int = 0  # exempt machines that aren't encrypted (left out of not_encrypted)
