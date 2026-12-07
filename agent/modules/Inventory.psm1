# Hardware / OS / network inventory.

Import-Module (Join-Path $PSScriptRoot 'Common.psm1')

function Get-AgentInventory {
    param([string]$AgentVersion)
    $cs = Get-CimInstance -ClassName Win32_ComputerSystem
    $os = Get-CimInstance -ClassName Win32_OperatingSystem
    $bios = Get-CimInstance -ClassName Win32_BIOS -ErrorAction SilentlyContinue

    $cv = 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion'
    $displayVersion = Get-AgentRegistryValue $cv 'DisplayVersion' (Get-AgentRegistryValue $cv 'ReleaseId')
    $ubr = Get-AgentRegistryValue $cv 'UBR'
    $build = if ($null -ne $ubr) { "$($os.BuildNumber).$ubr" } else { [string]$os.BuildNumber }

    # Primary adapter: up, with a default gateway
    $ip = $null; $mac = $null
    try {
        $cfg = Get-NetIPConfiguration -ErrorAction Stop |
            Where-Object { $_.IPv4DefaultGateway -and $_.NetAdapter.Status -eq 'Up' } |
            Sort-Object { $_.NetProfile.IPv4Connectivity -ne 'Internet' } | Select-Object -First 1
        if ($cfg) {
            $ip = @($cfg.IPv4Address)[0].IPAddress
            $mac = $cfg.NetAdapter.MacAddress
        }
    } catch { }
    if (-not $ip) {
        $nic = Get-CimInstance -ClassName Win32_NetworkAdapterConfiguration -Filter 'IPEnabled = TRUE' -ErrorAction SilentlyContinue |
            Where-Object { $_.DefaultIPGateway } | Select-Object -First 1
        if ($nic) { $ip = @($nic.IPAddress | Where-Object { $_ -match '^\d+\.\d+\.\d+\.\d+$' })[0]; $mac = $nic.MACAddress }
    }

    $serial = if ($bios) { ([string]$bios.SerialNumber).Trim() } else { $null }
    # Placeholder serials from white-box/VM firmware aren't useful for matching
    if ($serial -match '^(To be filled|Default string|System Serial Number|0+|None)$') { $serial = $null }

    return @{
        computer_name    = $env:COMPUTERNAME
        serial_number    = $serial
        manufacturer     = ([string]$cs.Manufacturer).Trim()
        model            = ([string]$cs.Model).Trim()
        operating_system = ([string]$os.Caption) -replace '^Microsoft\s+', ''
        windows_edition  = $displayVersion
        windows_build    = $build
        ip_address       = $ip
        mac_address      = $mac
        domain_name      = if ($cs.PartOfDomain) { $cs.Domain } else { $null }
        logged_in_user   = $cs.UserName
        agent_version    = $AgentVersion
    }
}

Export-ModuleMember -Function Get-AgentInventory
