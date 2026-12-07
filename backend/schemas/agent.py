"""Wire format between the PowerShell agent and the server. Keep in sync with agent/modules/*.psm1."""
from datetime import date, datetime, timezone
from typing import Any, List, Literal, Optional
from pydantic import BaseModel, Field, field_validator


class AgentModel(BaseModel):
    """Base for agent payloads. The DB stores naive UTC, so offset-aware timestamps are normalised here."""

    @field_validator("*", mode="after")
    @classmethod
    def _naive_utc(cls, v: Any) -> Any:
        if isinstance(v, datetime) and v.tzinfo is not None:
            return v.astimezone(timezone.utc).replace(tzinfo=None)
        return v


class AgentInventory(AgentModel):
    computer_name: str
    serial_number: Optional[str] = None
    manufacturer: Optional[str] = None
    model: Optional[str] = None
    operating_system: Optional[str] = None
    windows_edition: Optional[str] = None
    windows_build: Optional[str] = None
    ip_address: Optional[str] = None
    mac_address: Optional[str] = None
    domain_name: Optional[str] = None
    logged_in_user: Optional[str] = None
    agent_version: Optional[str] = None


class AgentRegisterRequest(AgentInventory):
    asset_tag: Optional[str] = None
    existing_agent_id: Optional[str] = None


class AgentRegisterResponse(BaseModel):
    endpoint_id: int
    agent_id: str
    agent_token: str
    checkin_interval: int


class AgentAntivirus(AgentModel):
    product_name: Optional[str] = None
    product_version: Optional[str] = None
    is_installed: bool = False
    real_time_protection: bool = False
    definition_version: Optional[str] = None
    definition_date: Optional[datetime] = None
    last_scan_date: Optional[datetime] = None
    last_scan_type: Literal['quick', 'full', 'custom', 'none'] = 'none'
    threats_detected: int = 0
    service_status: Literal['running', 'stopped', 'disabled', 'unknown'] = 'unknown'
    engine_version: Optional[str] = None
    # Third-party AV (via Security Center) reports only "definitions current", not a date
    definitions_up_to_date: Optional[bool] = None


class AgentFirewall(AgentModel):
    domain_profile_enabled: bool = False
    private_profile_enabled: bool = False
    public_profile_enabled: bool = False
    domain_inbound_action: Optional[str] = None
    private_inbound_action: Optional[str] = None
    public_inbound_action: Optional[str] = None


class AgentSecurity(AgentModel):
    bitlocker_status: Literal['encrypted', 'encrypting', 'decrypted', 'suspended', 'unknown'] = 'unknown'
    bitlocker_percentage: int = 0
    encryption_method: Optional[str] = None
    tpm_present: Optional[bool] = None
    tpm_version: Optional[str] = None
    tpm_enabled: Optional[bool] = None
    secure_boot_enabled: Optional[bool] = None
    uefi_enabled: Optional[bool] = None
    local_admin_accounts: List[str] = Field(default_factory=list)
    laps_configured: Optional[bool] = None
    laps_password_expiry: Optional[datetime] = None
    screen_lock_timeout: int = 0


class AgentUpdate(AgentModel):
    update_id: str
    title: Optional[str] = None
    description: Optional[str] = None
    kb_article: Optional[str] = None
    classification: Literal['security', 'critical', 'feature', 'driver', 'definition', 'other'] = 'other'
    severity: Literal['critical', 'important', 'moderate', 'low', 'unspecified'] = 'unspecified'
    status: Literal['installed', 'pending', 'failed', 'not_applicable', 'awaiting_reboot', 'downloading'] = 'pending'
    install_date: Optional[datetime] = None
    failure_reason: Optional[str] = None


class AgentPatch(AgentModel):
    patch_id: str  # usually the KB number, e.g. "KB5034441"
    title: str
    kb_article: Optional[str] = None
    severity: Literal['critical', 'high', 'medium', 'low'] = 'medium'
    release_date: Optional[date] = None
    cve_ids: List[str] = Field(default_factory=list)
    status: Literal['missing', 'installed', 'failed', 'not_applicable', 'pending'] = 'missing'
    installed_date: Optional[datetime] = None
    failure_reason: Optional[str] = None


class AgentSoftware(AgentModel):
    name: str
    version: Optional[str] = None
    publisher: Optional[str] = None
    install_date: Optional[date] = None
    install_location: Optional[str] = None
    size_bytes: Optional[int] = None
    is_system_component: bool = False
    uninstall_string: Optional[str] = None


class AgentUSBEvent(AgentModel):
    device_id: Optional[str] = None
    device_name: Optional[str] = None
    device_type: Literal['storage', 'hid', 'printer', 'network', 'other'] = 'storage'
    manufacturer: Optional[str] = None
    serial_number: Optional[str] = None
    vendor_id: Optional[str] = None
    product_id: Optional[str] = None
    action: Literal['connected', 'disconnected', 'blocked', 'allowed'] = 'connected'
    is_authorized: bool = False
    user_name: Optional[str] = None
    event_time: Optional[datetime] = None


class AgentPolicyResult(AgentModel):
    policy_id: str
    is_compliant: bool
    details: dict = Field(default_factory=dict)
    enforcement_status: Literal['pending', 'applied', 'failed', 'not_applicable', 'verified'] = 'verified'
    enforcement_message: Optional[str] = None
    previous_value: Optional[str] = None
    current_value: Optional[str] = None


class AgentCommandResult(AgentModel):
    id: int
    status: Literal['completed', 'failed']
    message: Optional[str] = None


class AgentCheckinRequest(AgentModel):
    inventory: AgentInventory
    antivirus: Optional[AgentAntivirus] = None
    firewall: Optional[AgentFirewall] = None
    security: Optional[AgentSecurity] = None
    # None = section not collected this cycle; [] = collected and empty
    updates: Optional[List[AgentUpdate]] = None
    patches: Optional[List[AgentPatch]] = None
    software: Optional[List[AgentSoftware]] = None
    usb_events: List[AgentUSBEvent] = Field(default_factory=list)
    policy_results: List[AgentPolicyResult] = Field(default_factory=list)
    command_results: List[AgentCommandResult] = Field(default_factory=list)


class AgentCheckinResponse(BaseModel):
    endpoint_id: int
    compliance_score: float
    checkin_interval: int
    policies: List[dict]
    commands: List[dict]
    usb_allowlist: List[dict]
    software_blocklist: List[dict]
    maintenance_windows: List[dict] = []
    agent_update: Optional[dict] = None
    server_time: datetime
