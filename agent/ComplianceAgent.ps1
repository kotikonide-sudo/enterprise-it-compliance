<#
.SYNOPSIS
    IT Compliance endpoint agent: collects device posture, evaluates policies, reports to the server.

.DESCRIPTION
    Installed by install.ps1 as a SYSTEM scheduled task that runs this script in a loop. Each cycle:
      1. registers with the server if it has no token
      2. collects inventory, antivirus, firewall, BitLocker/TPM, hardening, USB, updates, patches, software
      3. evaluates the policies received on the previous check-in (remediating only if enforcement is on)
      4. checks in, stores the new policies/allowlists, and runs any queued commands
    By default the agent is read-only. See EnforcementEnabled in config\agent.json.

.EXAMPLE
    .\ComplianceAgent.ps1 -ConfigPath C:\ProgramData\ITComplianceAgent\agent.json
    .\ComplianceAgent.ps1 -RunOnce -Console      # one cycle, log to the console
#>
[CmdletBinding()]
param(
    [string]$ConfigPath,
    [switch]$RunOnce,
    [switch]$Console,
    # Force a fresh Windows Update scan and software inventory this cycle
    [switch]$FullScan
)

$ErrorActionPreference = 'Stop'
$AgentVersion = '1.0.0'

Import-Module (Join-Path $PSScriptRoot 'modules\Common.psm1') -Force
foreach ($m in 'Communication', 'Inventory', 'Antivirus', 'Firewall', 'BitLocker', 'Security', 'USBControl',
    'SoftwareInventory', 'WindowsUpdate', 'PatchManagement', 'Compliance') {
    Import-Module (Join-Path $PSScriptRoot "modules\$m.psm1") -Force -DisableNameChecking
}
. (Join-Path $PSScriptRoot 'AgentConfig.ps1')

$Config = Get-AgentConfig -Path $ConfigPath
Initialize-AgentLog -Path (Join-Path $Config.DataDir 'logs\agent.log') -Level $Config.LogLevel -EchoToHost:$Console
Initialize-AgentHttp -Proxy $Config.Proxy
$State = Get-AgentState -Config $Config

# Commands that only read state are always allowed; everything else needs EnforcementEnabled
$ReadOnlyCommands = @('refresh_policies', 'collect_inventory', 'run_compliance_check', 'scan_updates')

function Invoke-Api {
    param([string]$Method, [string]$Path, $Body, [hashtable]$Headers = @{}, [switch]$NoAuth)
    $token = if ($NoAuth) { $null } else { Unprotect-AgentSecret $State.token }
    Invoke-AgentApi -ServerUrl $Config.ServerUrl -Method $Method -Path $Path -Body $Body -Token $token -Headers $Headers -TimeoutSeconds $Config.RequestTimeoutSeconds
}

function Register-Agent {
    if (-not $Config.RegistrationSecret) { throw 'RegistrationSecret is not set in the agent config' }
    $inv = Get-AgentInventory -AgentVersion $AgentVersion
    $body = @{}
    foreach ($k in $inv.Keys) { $body[$k] = $inv[$k] }
    if ($State.agent_id) { $body.existing_agent_id = $State.agent_id }
    if ($Config.AssetTag) { $body.asset_tag = $Config.AssetTag }
    $resp = Invoke-Api -Method POST -Path '/agent/register' -Body $body -Headers @{ 'X-Agent-Secret' = $Config.RegistrationSecret } -NoAuth
    $State.agent_id = $resp.agent_id
    $State.endpoint_id = $resp.endpoint_id
    $State.token = Protect-AgentSecret $resp.agent_token
    $State.checkin_interval = $resp.checkin_interval
    Save-AgentState -Config $Config -State $State
    Write-AgentLog -Message "Registered as endpoint $($resp.endpoint_id) (agent $($resp.agent_id))"
}

function Test-Due {
    param([string]$Key, [double]$Hours)
    if ($FullScan -or $script:ForceFull) { return $true }
    $last = $State[$Key]
    return (-not $last) -or (((Get-Date).ToUniversalTime() - [datetime]$last).TotalHours -ge $Hours)
}

function Get-Snapshot {
    $snap = @{}
    $snap.inventory = Get-AgentInventory -AgentVersion $AgentVersion
    $snap.antivirus = Invoke-AgentSafely 'Antivirus' { Get-AgentAntivirus }
    $snap.firewall = Invoke-AgentSafely 'Firewall' { Get-AgentFirewall }
    $snap.security = Invoke-AgentSafely 'Security' { Get-AgentSecurity }

    # Windows Update scans are slow (minutes); refresh every UpdateScanHours and reuse the cache between
    if (Test-Due 'updates_scanned_at' $Config.UpdateScanHours) {
        Write-AgentLog -Message 'Scanning Windows Update (this can take a few minutes)...'
        # try/catch rather than Invoke-AgentSafely: an empty result is valid and must not look like a failure
        try {
            $scan = @(Invoke-AgentUpdateScan)
            $State.updates_cache = $scan
            $State.updates_scanned_at = ConvertTo-AgentDate (Get-Date)
            Write-AgentLog -Message "Windows Update scan found $($scan.Count) update record(s)"
        } catch {
            Write-AgentLog -Level WARN -Message "Windows Update scan failed: $($_.Exception.Message)"
        }
    }
    if ($null -ne $State.updates_scanned_at) {
        $snap.updates_raw = @($State.updates_cache)
        $snap.updates = @(ConvertTo-AgentUpdatePayload $State.updates_cache)
        $snap.patches = @(Invoke-AgentSafely 'Patches' { @(Get-AgentPatches -Updates $State.updates_cache) } @())
    }

    if (Test-Due 'software_scanned_at' $Config.SoftwareInventoryHours) {
        try {
            $sw = @(Get-AgentSoftware)
            $State.software_cache = $sw
            $State.software_scanned_at = ConvertTo-AgentDate (Get-Date)
            $snap.software = $sw  # only sent when freshly collected (server replaces the inventory)
        } catch {
            Write-AgentLog -Level WARN -Message "Software inventory failed: $($_.Exception.Message)"
        }
    }
    $snap.software_cache = if ($null -ne $State.software_scanned_at) { @($State.software_cache) } else { $null }

    $usb = Invoke-AgentSafely 'USB' { Get-AgentUsbEvents -PreviousDevices $State.usb_devices -Allowlist $State.usb_allowlist }
    $snap.usb_events = @()
    if ($usb) {
        $snap.usb_events = @($usb.events)
        $State.usb_devices = @($usb.devices)
    }
    return $snap
}

function Invoke-AgentCommand {
    param($Command)
    $type = [string]$Command.command_type
    $p = ConvertTo-AgentHashtable $Command.parameters
    if (-not $p) { $p = @{} }
    if ($type -notin $ReadOnlyCommands -and -not $Config.EnforcementEnabled) {
        throw "Remote actions are disabled on this endpoint (EnforcementEnabled = false)"
    }
    switch ($type) {
        'refresh_policies'      { return 'Policies refreshed' }
        'collect_inventory'     { $script:ForceFull = $true; return 'Full inventory will be sent on next check-in' }
        'run_compliance_check'  { return 'Compliance check will run on next check-in' }
        'scan_updates'          { $State.updates_scanned_at = $null; return 'Windows Update scan scheduled' }
        'install_updates'       {
            if ($p.respect_maintenance_window -and -not (Test-InMaintenanceWindow -Windows $State.maintenance_windows -RequireReboot:([bool]$p.allow_reboot))) {
                throw 'Outside maintenance window; will not install now'
            }
            $msg = Install-AgentUpdates -UpdateIds @($p.update_ids) -AllowReboot:([bool]$p.allow_reboot)
            $State.updates_scanned_at = $null
            return $msg
        }
        'install_patches'       {
            $msg = Install-AgentPatches -KbArticles @($p.kb_articles) -AllowReboot:([bool]$p.allow_reboot)
            $State.updates_scanned_at = $null
            return $msg
        }
        'av_scan'               { return Start-AgentAntivirusScan -ScanType $(if ($p.scan_type) { $p.scan_type } else { 'quick' }) }
        'av_update_definitions' { return Update-AgentAntivirusDefinitions }
        'firewall_enable'       { return Enable-AgentFirewall }
        'bitlocker_enable'      { return Enable-AgentBitLocker }
        'bitlocker_resume'      { return Resume-AgentBitLocker }
        'reboot'                { shutdown.exe /r /t 300 /c 'IT Compliance: restart requested by your administrator (5 minutes)' | Out-Null; return 'Reboot scheduled in 5 minutes' }
        'restart_agent'         { $script:RestartRequested = $true; return 'Agent restarting' }
        default                 { throw "Unknown command '$type'" }
    }
}

function Invoke-AgentCycle {
    if (-not $State.token -or -not (Unprotect-AgentSecret $State.token)) { Register-Agent }
    $script:ForceFull = $false

    $snap = Get-Snapshot
    $results = @(Invoke-AgentPolicyEvaluation -Policies $State.policies -Snapshot $snap -Blocklist $State.software_blocklist `
            -EnforcementEnabled ([bool]$Config.EnforcementEnabled) -AllowCustomScripts ([bool]$Config.AllowCustomScripts))

    $body = @{
        inventory          = $snap.inventory
        antivirus          = $snap.antivirus
        firewall           = $snap.firewall
        security           = $snap.security
        usb_events         = @($snap.usb_events)
        policy_results     = $results
        command_results    = @($State.pending_command_results)
    }
    # null = "not collected this cycle"; the server keeps the previous data
    if ($null -ne $snap.updates) { $body.updates = @($snap.updates) }
    if ($null -ne $snap.patches) { $body.patches = @($snap.patches) }
    if ($null -ne $snap.software) { $body.software = @($snap.software) }

    try {
        $resp = Invoke-Api -Method POST -Path '/agent/checkin' -Body $body
    } catch {
        if ($_.Exception.Data['StatusCode'] -eq 401) {
            Write-AgentLog -Level WARN -Message 'Token rejected; re-registering'
            $State.token = $null
            Register-Agent
            $resp = Invoke-Api -Method POST -Path '/agent/checkin' -Body $body
        } else { throw }
    }

    $State.pending_command_results = @()
    $previousPolicies = (@($State.policies) | ForEach-Object { "$($_.policy_id):$($_.version)" }) -join ','
    $State.policies = @(ConvertTo-AgentList $resp.policies)
    $State.usb_allowlist = @(ConvertTo-AgentList $resp.usb_allowlist)
    $State.software_blocklist = @(ConvertTo-AgentList $resp.software_blocklist)
    $State.maintenance_windows = @(ConvertTo-AgentList $resp.maintenance_windows)
    $State.checkin_interval = [int]$resp.checkin_interval
    $State.last_checkin = ConvertTo-AgentDate (Get-Date)
    $policiesChanged = $previousPolicies -ne ((@($State.policies) | ForEach-Object { "$($_.policy_id):$($_.version)" }) -join ',')

    Write-AgentLog -Message ("Checked in: score {0}%, {1} policies, {2} command(s), {3} policy result(s) sent" -f $resp.compliance_score, @($State.policies).Count, @($resp.commands).Count, $results.Count)
    if ($resp.agent_update) {
        # Self-update is deliberately not automatic; packages should be deployed through the normal software channel
        Write-AgentLog -Level WARN -Message "Server reports agent version $($resp.agent_update.version) is current (this is $AgentVersion)"
    }

    foreach ($cmd in @($resp.commands)) {
        if (-not $cmd) { continue }
        try {
            $msg = Invoke-AgentCommand -Command $cmd
            $State.pending_command_results += @{ id = [int]$cmd.id; status = 'completed'; message = [string]$msg }
            Write-AgentLog -Message "Command $($cmd.id) $($cmd.command_type): $msg"
        } catch {
            $State.pending_command_results += @{ id = [int]$cmd.id; status = 'failed'; message = $_.Exception.Message }
            Write-AgentLog -Level WARN -Message "Command $($cmd.id) $($cmd.command_type) failed: $($_.Exception.Message)"
        }
    }
    Save-AgentState -Config $Config -State $State
    # Report command results / first policy evaluation without waiting a full interval
    return ($State.pending_command_results.Count -gt 0 -or $policiesChanged -or $script:ForceFull)
}

Write-AgentLog -Message "Agent $AgentVersion starting (server $($Config.ServerUrl), enforcement $(if ($Config.EnforcementEnabled) { 'ENABLED' } else { 'disabled' }), elevated: $(Test-AgentElevated))"
$script:RestartRequested = $false
$followUps = 0
while ($true) {
    $again = $false
    try {
        $again = Invoke-AgentCycle
    } catch {
        Write-AgentLog -Level ERROR -Message "Check-in cycle failed: $($_.Exception.Message)"
        Save-AgentState -Config $Config -State $State
    }
    if ($script:RestartRequested) { Write-AgentLog -Message 'Exiting for restart'; exit 0 }
    # A quick follow-up cycle reports command results and evaluates newly received policies (max 2 in a row)
    if ($again -and $followUps -lt 2) { $followUps++; Start-Sleep -Seconds 5; continue }
    $followUps = 0
    if ($RunOnce) { break }
    $interval = if ($State.checkin_interval) { [int]$State.checkin_interval } else { [int]$Config.CheckinIntervalSeconds }
    # Jitter so a fleet rebooted together doesn't check in in lockstep
    Start-Sleep -Seconds ([Math]::Max(30, $interval + (Get-Random -Minimum (-[int]($interval * 0.1)) -Maximum ([int]($interval * 0.1) + 1))))
}
