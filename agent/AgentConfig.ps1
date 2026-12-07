# Configuration and persistent state for the compliance agent. Dot-sourced by ComplianceAgent.ps1.
#
# Config (agent.json) is written by install.ps1 and contains the registration secret, so it lives in
# ProgramData with an ACL limited to SYSTEM and Administrators. State (state.json) holds the agent's
# identity, its DPAPI-protected API token, the last policies received, and cached scan results.

$script:ConfigDefaults = @{
    ServerUrl              = 'http://localhost:8000'
    RegistrationSecret     = ''
    CheckinIntervalSeconds = 300
    # Off by default: the agent only reads and reports. When true, enforce-mode policies are remediated
    # and state-changing commands (install updates, enable firewall, USB block, reboot...) are executed.
    EnforcementEnabled     = $false
    # Custom policies run server-supplied PowerShell. Requires EnforcementEnabled as well.
    AllowCustomScripts     = $false
    # "system" = use the Windows proxy settings, "none" = connect directly, or a proxy URL
    Proxy                  = 'system'
    UpdateScanHours        = 6
    SoftwareInventoryHours = 24
    RequestTimeoutSeconds  = 60
    DataDir                = ''
    LogLevel               = 'INFO'
    AssetTag               = ''
}

function Get-AgentConfig {
    param([string]$Path)
    if (-not $Path) { $Path = Join-Path $PSScriptRoot 'config\agent.json' }
    if (-not (Test-Path $Path)) { throw "Config file not found: $Path" }
    $raw = ConvertTo-AgentHashtable (Get-Content -Path $Path -Raw -Encoding UTF8 | ConvertFrom-Json)
    $config = @{}
    foreach ($k in $script:ConfigDefaults.Keys) { $config[$k] = $script:ConfigDefaults[$k] }
    foreach ($k in $raw.Keys) { $config[$k] = $raw[$k] }
    $config.ServerUrl = ([string]$config.ServerUrl).TrimEnd('/')
    if (-not $config.ServerUrl) { throw 'ServerUrl is not set in the agent config' }
    if (-not $config.DataDir) {
        # Installed as SYSTEM -> ProgramData; a manual run as a standard user falls back to LocalAppData
        $config.DataDir = if (Test-AgentElevated) { Join-Path $env:ProgramData 'ITComplianceAgent' } else { Join-Path $env:LOCALAPPDATA 'ITComplianceAgent' }
    }
    if (-not (Test-Path $config.DataDir)) { New-Item -ItemType Directory -Path $config.DataDir -Force | Out-Null }
    $config.ConfigPath = (Resolve-Path $Path).Path
    return $config
}

function Get-AgentStatePath { param($Config) Join-Path $Config.DataDir 'state.json' }

function Get-AgentState {
    param($Config)
    $path = Get-AgentStatePath $Config
    $state = @{}
    if (Test-Path $path) {
        try { $state = ConvertTo-AgentHashtable (Get-Content -Path $path -Raw -Encoding UTF8 | ConvertFrom-Json) }
        catch { Write-AgentLog -Level WARN -Message "State file unreadable, starting fresh: $($_.Exception.Message)" }
    }
    foreach ($k in 'policies', 'usb_allowlist', 'software_blocklist', 'pending_command_results', 'usb_devices', 'maintenance_windows') {
        if ($null -eq $state[$k]) { $state[$k] = @() }
    }
    return $state
}

function Save-AgentState {
    param($Config, $State)
    $path = Get-AgentStatePath $Config
    $tmp = "$path.tmp"
    ConvertTo-Json -InputObject $State -Depth 10 | Set-Content -Path $tmp -Encoding UTF8
    Move-Item -Path $tmp -Destination $path -Force
}

function Protect-AgentSecret {
    <# DPAPI, scoped to the account running the agent (SYSTEM when installed). #>
    param([string]$PlainText)
    if (-not $PlainText) { return $null }
    return ConvertTo-SecureString -String $PlainText -AsPlainText -Force | ConvertFrom-SecureString
}

function Unprotect-AgentSecret {
    param([string]$Protected)
    if (-not $Protected) { return $null }
    try {
        $secure = ConvertTo-SecureString -String $Protected
        $bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
        try { return [Runtime.InteropServices.Marshal]::PtrToStringBSTR($bstr) } finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr) }
    } catch {
        # Token was protected by a different account (e.g. state copied between users): force re-registration
        return $null
    }
}
