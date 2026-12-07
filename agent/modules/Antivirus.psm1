# Antivirus status. Prefers an active third-party product registered with Windows Security Center
# (Defender switches to passive mode when one is installed), otherwise reads Microsoft Defender directly.

Import-Module (Join-Path $PSScriptRoot 'Common.psm1')

# Security Center productState bit flags (undocumented but stable across Windows versions)
$script:WSC_ENABLED = 0x1000
$script:WSC_OUT_OF_DATE = 0x10

function Get-SecurityCenterAntivirus {
    try {
        return @(Get-CimInstance -Namespace root/SecurityCenter2 -ClassName AntiVirusProduct -ErrorAction Stop)
    } catch {
        # Not available on Windows Server
        return @()
    }
}

function Get-AgentAntivirus {
    $products = Get-SecurityCenterAntivirus
    $thirdParty = $products | Where-Object {
        $_.displayName -notmatch 'Defender' -and (($_.productState -band $script:WSC_ENABLED) -ne 0)
    } | Select-Object -First 1

    if ($thirdParty) {
        return @{
            product_name           = $thirdParty.displayName
            product_version        = $null
            is_installed           = $true
            real_time_protection   = $true
            definition_version     = $null
            definition_date        = $null
            definitions_up_to_date = (($thirdParty.productState -band $script:WSC_OUT_OF_DATE) -eq 0)
            last_scan_date         = $null
            last_scan_type         = 'none'
            threats_detected       = 0
            service_status         = 'running'
            engine_version         = $null
        }
    }

    $mp = $null
    try { $mp = Get-MpComputerStatus -ErrorAction Stop } catch { }
    if ($mp) {
        $svc = Get-Service -Name WinDefend -ErrorAction SilentlyContinue
        $serviceStatus = 'unknown'
        if ($svc) {
            if ($svc.StartType -eq 'Disabled') { $serviceStatus = 'disabled' }
            elseif ($svc.Status -eq 'Running') { $serviceStatus = 'running' }
            else { $serviceStatus = 'stopped' }
        }
        $quick = $mp.QuickScanEndTime; $full = $mp.FullScanEndTime
        $scanType = 'none'; $scanDate = $null
        if ($full -and (-not $quick -or $full -ge $quick)) { $scanType = 'full'; $scanDate = $full }
        elseif ($quick) { $scanType = 'quick'; $scanDate = $quick }

        $threats = 0
        try {
            # Unresolved detections only; needs elevation on some builds
            $threats = @(Get-MpThreat -ErrorAction Stop | Where-Object { $_.IsActive }).Count
        } catch {
            Write-AgentLog -Level DEBUG -Message "Get-MpThreat unavailable: $($_.Exception.Message)"
        }

        return @{
            product_name         = 'Microsoft Defender Antivirus'
            product_version      = $mp.AMProductVersion
            is_installed         = $true
            # Passive mode (another AV registered but disabled) reports RTP off: that is a real gap
            real_time_protection = [bool]$mp.RealTimeProtectionEnabled
            definition_version   = $mp.AntivirusSignatureVersion
            definition_date      = ConvertTo-AgentDate $mp.AntivirusSignatureLastUpdated
            last_scan_date       = ConvertTo-AgentDate $scanDate
            last_scan_type       = $scanType
            threats_detected     = [int]$threats
            service_status       = $serviceStatus
            engine_version       = $mp.AMEngineVersion
        }
    }

    $any = $products | Select-Object -First 1
    return @{
        product_name         = if ($any) { $any.displayName } else { $null }
        is_installed         = [bool]$any
        real_time_protection = $false
        last_scan_type       = 'none'
        threats_detected     = 0
        service_status       = if ($any) { 'stopped' } else { 'unknown' }
    }
}

function Start-AgentAntivirusScan {
    param([ValidateSet('quick', 'full')][string]$ScanType = 'quick')
    $type = if ($ScanType -eq 'full') { 'FullScan' } else { 'QuickScan' }
    # -AsJob so a full scan doesn't block check-ins for hours
    Start-MpScan -ScanType $type -AsJob | Out-Null
    return "$type started"
}

function Update-AgentAntivirusDefinitions {
    Update-MpSignature -ErrorAction Stop
    return "Definitions updated to $((Get-MpComputerStatus).AntivirusSignatureVersion)"
}

function Enable-AgentRealtimeProtection {
    Set-MpPreference -DisableRealtimeMonitoring $false -ErrorAction Stop
}

Export-ModuleMember -Function Get-AgentAntivirus, Start-AgentAntivirusScan, Update-AgentAntivirusDefinitions, Enable-AgentRealtimeProtection
