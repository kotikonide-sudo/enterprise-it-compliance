# Installed software from the Uninstall registry keys (machine-wide plus loaded user profiles).

Import-Module (Join-Path $PSScriptRoot 'Common.psm1')

function Get-AgentSoftware {
    $roots = @(
        'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall',
        'HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall'
    )
    foreach ($hive in Get-ChildItem -Path 'Registry::HKEY_USERS' -ErrorAction SilentlyContinue | Where-Object { $_.PSChildName -match '^S-1-(5-21|12-1)-[\d-]+$' }) {
        $roots += "Registry::HKEY_USERS\$($hive.PSChildName)\Software\Microsoft\Windows\CurrentVersion\Uninstall"
    }

    $seen = @{}
    foreach ($root in $roots) {
        if (-not (Test-Path $root)) { continue }
        foreach ($key in Get-ChildItem -Path $root -ErrorAction SilentlyContinue) {
            $p = Get-ItemProperty -Path $key.PSPath -ErrorAction SilentlyContinue
            if (-not $p -or -not $p.DisplayName) { continue }
            # Skip patches/updates that register as children of another product
            if ($p.PSObject.Properties['ParentKeyName'] -and $p.ParentKeyName) { continue }
            if ($p.PSObject.Properties['ReleaseType'] -and $p.ReleaseType -match 'Update|Hotfix') { continue }
            $name = ([string]$p.DisplayName).Trim()
            $version = if ($p.PSObject.Properties['DisplayVersion']) { [string]$p.DisplayVersion } else { $null }
            $dedupe = "$name|$version"
            if ($seen.ContainsKey($dedupe)) { continue }
            $seen[$dedupe] = $true
            $size = $null
            if ($p.PSObject.Properties['EstimatedSize'] -and $p.EstimatedSize) { $size = [int64]$p.EstimatedSize * 1024 }
            @{
                name                = $name.Substring(0, [Math]::Min(300, $name.Length))
                version             = $version
                publisher           = if ($p.PSObject.Properties['Publisher']) { [string]$p.Publisher } else { $null }
                install_date        = if ($p.PSObject.Properties['InstallDate']) { ConvertTo-AgentDateOnly $p.InstallDate } else { $null }
                install_location    = if ($p.PSObject.Properties['InstallLocation'] -and $p.InstallLocation) { ([string]$p.InstallLocation).Substring(0, [Math]::Min(500, ([string]$p.InstallLocation).Length)) } else { $null }
                size_bytes          = $size
                is_system_component = ($p.PSObject.Properties['SystemComponent'] -and [int]$p.SystemComponent -eq 1)
                uninstall_string    = if ($p.PSObject.Properties['UninstallString'] -and $p.UninstallString) { ([string]$p.UninstallString).Substring(0, [Math]::Min(500, ([string]$p.UninstallString).Length)) } else { $null }
            }
        }
    }
}

function Find-AgentBlockedSoftware {
    <# Same matching rule as the server: case-insensitive name substring, plus publisher substring if set. #>
    param($Software, $Blocklist)
    foreach ($s in @($Software)) {
        foreach ($b in @($Blocklist)) {
            if (-not $b -or -not $b.name) { continue }
            if (([string]$s.name).ToLower().Contains(([string]$b.name).ToLower())) {
                if (-not $b.publisher -or ([string]$s.publisher).ToLower().Contains(([string]$b.publisher).ToLower())) { $s; break }
            }
        }
    }
}

Export-ModuleMember -Function Get-AgentSoftware, Find-AgentBlockedSoftware
