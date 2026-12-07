# Policy evaluation and (optional) enforcement.
#
# Each category has a checker that returns @{ compliant; current; expected; message } and, where safe,
# a remediation. Remediation runs only when the policy is in "enforce" mode AND the local agent config
# has EnforcementEnabled = true; otherwise violations are reported with enforcement_status "pending".

Import-Module (Join-Path $PSScriptRoot 'Common.psm1')
Import-Module (Join-Path $PSScriptRoot 'USBControl.psm1')
Import-Module (Join-Path $PSScriptRoot 'Firewall.psm1')
Import-Module (Join-Path $PSScriptRoot 'Antivirus.psm1')
Import-Module (Join-Path $PSScriptRoot 'Security.psm1')
Import-Module (Join-Path $PSScriptRoot 'SoftwareInventory.psm1')

function Get-Setting {
    param($Settings, [string]$Name, $Default)
    if ($Settings -and $Settings.ContainsKey($Name) -and $null -ne $Settings[$Name]) { return $Settings[$Name] }
    return $Default
}

function New-Check {
    param([bool]$Compliant, $Current, $Expected, [string]$Message)
    return @{ compliant = $Compliant; current = [string]$Current; expected = [string]$Expected; message = $Message }
}

function Get-DaysSince {
    param($IsoDate)
    if (-not $IsoDate) { return $null }
    return ((Get-Date).ToUniversalTime() - [datetime]$IsoDate).TotalDays
}

# --- Checkers. $S = policy settings, $D = collected snapshot. Live state is re-read where remediation applies. ---

function Test-UsbPolicy {
    param($S, $D)
    $want = Get-Setting $S 'storage_access' 'block'
    $state = Get-AgentUsbStoragePolicy
    New-Check ($state.mode -eq $want) $state.mode $want "USB storage is '$($state.mode)' (USBSTOR Start=$($state.usbstor_start), WriteProtect=$($state.write_protect))"
}

function Test-AntivirusPolicy {
    param($S, $D)
    $av = $D.antivirus
    if (-not $av) { return New-Check $false 'unknown' 'protected' 'Antivirus status could not be read' }
    $problems = @()
    if (-not $av.is_installed) { $problems += 'no antivirus installed' }
    if ((Get-Setting $S 'require_realtime' $true) -and -not $av.real_time_protection) { $problems += 'real-time protection off' }
    $maxDef = [int](Get-Setting $S 'max_definition_age_days' 3)
    $defAge = Get-DaysSince $av.definition_date
    if ($null -ne $av.definitions_up_to_date) { if (-not $av.definitions_up_to_date) { $problems += 'definitions out of date' } }
    elseif ($null -eq $defAge -or $defAge -gt $maxDef) { $problems += "definitions older than $maxDef days" }
    if ($av.last_scan_type -ne 'none' -or $av.product_name -match 'Defender') {
        $maxScan = [int](Get-Setting $S 'max_scan_age_days' 7)
        $scanAge = Get-DaysSince $av.last_scan_date
        if ($null -eq $scanAge -or $scanAge -gt $maxScan) { $problems += "no scan in $maxScan days" }
    }
    $required = Get-Setting $S 'required_product' ''
    # "Windows Defender" and "Microsoft Defender Antivirus" are the same product
    $requiredKey = ([string]$required) -replace '^(Windows|Microsoft)\s+', ''
    if ($requiredKey -and ([string]$av.product_name) -notmatch [regex]::Escape(($requiredKey -split '\s+')[0])) {
        $problems += "required product '$required' not active (found '$($av.product_name)')"
    }
    New-Check ($problems.Count -eq 0) $av.product_name 'protected' ($(if ($problems) { $problems -join '; ' } else { 'Antivirus healthy' }))
}

function Test-FirewallPolicy {
    param($S, $D)
    $fw = Get-AgentFirewall
    $problems = @()
    foreach ($p in 'domain', 'private', 'public') {
        if ((Get-Setting $S "${p}_enabled" $true) -and -not $fw["${p}_profile_enabled"]) { $problems += "$p profile off" }
    }
    $action = Get-Setting $S 'public_inbound_action' 'Block'
    if ($action -and $fw.public_inbound_action -ne $action) { $problems += "public inbound is $($fw.public_inbound_action)" }
    New-Check ($problems.Count -eq 0) ($(if ($problems) { $problems -join '; ' } else { 'all profiles on' })) 'all profiles on' ($(if ($problems) { $problems -join '; ' } else { 'Firewall compliant' }))
}

function Test-BitLockerPolicy {
    param($S, $D)
    $sec = $D.security
    $problems = @()
    if ((Get-Setting $S 'require_encryption' $true) -and $sec.bitlocker_status -ne 'encrypted') { $problems += "system drive is $($sec.bitlocker_status)" }
    if ((Get-Setting $S 'require_tpm' $false) -and $sec.tpm_present -eq $false) { $problems += 'no TPM' }
    New-Check ($problems.Count -eq 0) $sec.bitlocker_status 'encrypted' ($(if ($problems) { $problems -join '; ' } else { 'System drive encrypted' }))
}

function Test-ScreenLockPolicy {
    param($S, $D)
    $max = [int](Get-Setting $S 'max_timeout_seconds' 900)
    $t = [int](Get-AgentScreenLockTimeout)
    New-Check ($t -gt 0 -and $t -le $max) "$t s" "<= $max s" ($(if ($t -eq 0) { 'No automatic screen lock' } elseif ($t -gt $max) { "Locks after $t s" } else { "Locks after $t s" }))
}

function Test-AccountPolicy {
    param($S, $D)
    $sec = $D.security
    $problems = @()
    $maxAdmins = [int](Get-Setting $S 'max_local_admins' 2)
    $admins = @($sec.local_admin_accounts)
    if ($admins.Count -gt $maxAdmins) { $problems += "$($admins.Count) local admins (max $maxAdmins)" }
    if ((Get-Setting $S 'require_laps' $false) -and $sec.laps_configured -eq $false) { $problems += 'LAPS not configured' }
    if (Get-Setting $S 'disable_guest' $false) {
        try {
            $guest = Get-LocalUser | Where-Object { $_.SID.Value -like '*-501' } | Select-Object -First 1
            if ($guest -and $guest.Enabled) { $problems += 'Guest account enabled' }
        } catch { }
    }
    New-Check ($problems.Count -eq 0) ($admins -join ', ') "<= $maxAdmins admins" ($(if ($problems) { $problems -join '; ' } else { 'Account policy met' }))
}

function Test-WindowsUpdatePolicy {
    param($S, $D)
    if ($null -eq $D.updates_raw) { return New-Check $false 'unknown' 'up to date' 'Windows Update has not been scanned yet' }
    $maxDays = [int](Get-Setting $S 'max_pending_days' 14)
    $overdue = @($D.updates_raw | Where-Object {
            $_.status -in 'pending', 'failed', 'downloading' -and $_.classification -in 'security', 'critical' -and
            ($null -eq $_.release_date -or (Get-DaysSince $_.release_date) -gt $maxDays)
        })
    $titles = ($overdue | Select-Object -First 3 | ForEach-Object { $_.kb_article }) -join ', '
    New-Check ($overdue.Count -eq 0) "$($overdue.Count) overdue" '0 overdue' ($(if ($overdue) { "$($overdue.Count) security update(s) pending > $maxDays days: $titles" } else { 'No overdue security updates' }))
}

function Test-PatchPolicy {
    param($S, $D)
    if ($null -eq $D.patches) { return New-Check $false 'unknown' 'patched' 'Patch status not collected yet' }
    $limits = @{ critical = [int](Get-Setting $S 'max_critical_age_days' 7); high = [int](Get-Setting $S 'max_high_age_days' 14); medium = [int](Get-Setting $S 'max_medium_age_days' 30) }
    $late = @($D.patches | Where-Object {
            $_.status -in 'missing', 'failed' -and $limits.ContainsKey($_.severity) -and
            ($null -eq $_.release_date -or (Get-DaysSince $_.release_date) -gt $limits[$_.severity])
        })
    New-Check ($late.Count -eq 0) "$($late.Count) late" '0 late' ($(if ($late) { "Missing: $((($late | Select-Object -First 5) | ForEach-Object { "$($_.patch_id) ($($_.severity))" }) -join ', ')" } else { 'Patches within SLA' }))
}

function Test-SoftwarePolicy {
    param($S, $D, $Blocklist)
    if ($null -eq $D.software_cache) { return New-Check $true 'unknown' 'none blocked' 'Software inventory not collected yet' }
    $hits = @(Find-AgentBlockedSoftware -Software $D.software_cache -Blocklist $Blocklist)
    New-Check ($hits.Count -eq 0) (($hits | ForEach-Object { $_.name }) -join ', ') 'none' ($(if ($hits) { "Blocked software installed: $(($hits | Select-Object -First 5 | ForEach-Object { $_.name }) -join ', ')" } else { 'No blocked software' }))
}

function Test-CustomPolicy {
    param($S, $D, [bool]$AllowScripts)
    $script = Get-Setting $S 'script' ''
    if (-not $script) { return New-Check $true '' '' 'No script configured' }
    if (-not $AllowScripts) { return @{ compliant = $true; not_applicable = $true; message = 'Custom scripts are disabled in the agent configuration' } }
    $job = Start-Job -ScriptBlock ([scriptblock]::Create($script))
    if (-not (Wait-Job $job -Timeout 60)) { Stop-Job $job; Remove-Job $job -Force; return New-Check $false 'timeout' '' 'Script timed out after 60 s' }
    $out = ((Receive-Job $job 2>&1) | Out-String).Trim()
    Remove-Job $job -Force
    $expected = [string](Get-Setting $S 'expected_output' '')
    New-Check ($out -eq $expected.Trim()) $out $expected "Script output: $out"
}

# --- Remediations (only reached when enforcement is allowed) ---

$script:Remediations = @{
    usb          = { param($S) Set-AgentUsbStoragePolicy -Mode (Get-Setting $S 'storage_access' 'block') }
    firewall     = { param($S) Enable-AgentFirewall }
    antivirus    = { param($S) Enable-AgentRealtimeProtection; 'Real-time protection enabled' }
    screen_lock  = { param($S) Set-AgentScreenLockTimeout -Seconds ([int](Get-Setting $S 'max_timeout_seconds' 900)) }
}

function Invoke-AgentPolicyEvaluation {
    param(
        $Policies,
        [Parameter(Mandatory)][hashtable]$Snapshot,
        $Blocklist,
        [bool]$EnforcementEnabled = $false,
        [bool]$AllowCustomScripts = $false
    )
    $checkers = @{
        usb = 'Test-UsbPolicy'; antivirus = 'Test-AntivirusPolicy'; firewall = 'Test-FirewallPolicy'; bitlocker = 'Test-BitLockerPolicy'
        screen_lock = 'Test-ScreenLockPolicy'; account_security = 'Test-AccountPolicy'; windows_update = 'Test-WindowsUpdatePolicy'
        security_patch = 'Test-PatchPolicy'
    }
    foreach ($p in @($Policies)) {
        if (-not $p) { continue }
        $settings = if ($p.settings) { $p.settings } else { @{} }
        $category = [string]$p.category
        try {
            $check = switch ($category) {
                'software' { Test-SoftwarePolicy -S $settings -D $Snapshot -Blocklist $Blocklist }
                'custom' { Test-CustomPolicy -S $settings -D $Snapshot -AllowScripts ($AllowCustomScripts -and $EnforcementEnabled) }
                default {
                    if ($checkers.ContainsKey($category)) { & $checkers[$category] -S $settings -D $Snapshot }
                    else { @{ compliant = $true; not_applicable = $true; message = "Category '$category' not supported by this agent version" } }
                }
            }
            $result = @{
                policy_id = $p.policy_id; is_compliant = [bool]$check.compliant
                details = @{ category = $category; current = $check.current; expected = $check.expected; version = $p.version }
                enforcement_status = 'verified'; enforcement_message = $check.message
                previous_value = $check.current; current_value = $check.current
            }
            if ($check.not_applicable) { $result.enforcement_status = 'not_applicable' }
            elseif (-not $check.compliant) {
                $result.enforcement_status = 'pending'
                if ($p.enforcement_mode -eq 'enforce' -and $script:Remediations.ContainsKey($category)) {
                    if (-not $EnforcementEnabled) {
                        $result.enforcement_message = "$($check.message) (not remediated: enforcement disabled in agent config)"
                    } else {
                        try {
                            $msg = & $script:Remediations[$category] $settings
                            $after = & $checkers[$category] -S $settings -D $Snapshot
                            $result.is_compliant = [bool]$after.compliant
                            $result.current_value = $after.current
                            $result.enforcement_status = if ($after.compliant) { 'applied' } else { 'failed' }
                            $result.enforcement_message = "Remediated: $msg. Now: $($after.message)"
                            Write-AgentLog -Message "Policy $($p.policy_id): $($result.enforcement_message)"
                        } catch {
                            $result.enforcement_status = 'failed'
                            $result.enforcement_message = "$($check.message). Remediation failed: $($_.Exception.Message)"
                            Write-AgentLog -Level WARN -Message "Policy $($p.policy_id) remediation failed: $($_.Exception.Message)"
                        }
                    }
                } elseif ($p.enforcement_mode -eq 'enforce') {
                    $result.enforcement_message = "$($check.message) (manual remediation required)"
                }
            }
            $result
        } catch {
            Write-AgentLog -Level WARN -Message "Policy $($p.policy_id) evaluation failed: $($_.Exception.Message)"
            @{ policy_id = $p.policy_id; is_compliant = $false; details = @{ category = $category; error = $_.Exception.Message }
               enforcement_status = 'failed'; enforcement_message = "Evaluation error: $($_.Exception.Message)" }
        }
    }
}

Export-ModuleMember -Function Invoke-AgentPolicyEvaluation
