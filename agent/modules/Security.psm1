# Device hardening: Secure Boot/UEFI, local administrators, LAPS, screen lock. Combined with BitLocker/TPM.

Import-Module (Join-Path $PSScriptRoot 'Common.psm1')
Import-Module (Join-Path $PSScriptRoot 'BitLocker.psm1')

function Get-AgentSecureBoot {
    $state = 'HKLM:\SYSTEM\CurrentControlSet\Control\SecureBoot\State'
    try {
        $on = Confirm-SecureBootUEFI -ErrorAction Stop
        return @{ secure_boot_enabled = [bool]$on; uefi_enabled = $true }
    } catch [System.PlatformNotSupportedException] {
        return @{ secure_boot_enabled = $false; uefi_enabled = $false }
    } catch {
        # Not elevated: the registry mirror is readable by standard users
        if (Test-Path $state) {
            return @{ secure_boot_enabled = ((Get-AgentRegistryValue $state 'UEFISecureBootEnabled' 0) -eq 1); uefi_enabled = $true }
        }
        return @{ secure_boot_enabled = $null; uefi_enabled = $null }
    }
}

function Get-AgentLocalAdmins {
    # Resolve the group by well-known SID so it works on non-English Windows
    $name = (New-Object Security.Principal.SecurityIdentifier('S-1-5-32-544')).Translate([Security.Principal.NTAccount]).Value.Split('\')[-1]
    $group = [ADSI]"WinNT://$env:COMPUTERNAME/$name,group"
    foreach ($m in @($group.Invoke('Members'))) {
        $path = [string]$m.GetType().InvokeMember('ADsPath', 'GetProperty', $null, $m, $null)
        $parts = ($path -replace '^WinNT://', '').Split('/')
        # Local accounts come back as WORKGROUP/COMPUTER/name; keep COMPUTER\name
        if ($parts.Count -ge 3) { "$($parts[-2])\$($parts[-1])" } else { $parts -join '\' }
    }
}

function Test-AgentLaps {
    $checks = @(
        @('HKLM:\SOFTWARE\Microsoft\Policies\LAPS', 'BackupDirectory'),            # Windows LAPS via Intune/CSP
        @('HKLM:\SOFTWARE\Policies\Microsoft\Windows\LAPS', 'BackupDirectory'),    # Windows LAPS via GPO
        @('HKLM:\SOFTWARE\Policies\Microsoft Services\AdmPwd', 'AdmPwdEnabled')    # Legacy Microsoft LAPS
    )
    foreach ($c in $checks) {
        $v = Get-AgentRegistryValue $c[0] $c[1] 0
        if ([int]$v -gt 0) { return $true }
    }
    return $false
}

function Get-AgentScreenLockTimeout {
    <# Effective lock timeout in seconds (0 = none): the strictest of machine inactivity policy and secure screensaver. #>
    $candidates = @()
    $machine = [int](Get-AgentRegistryValue 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System' 'InactivityTimeoutSecs' 0)
    if ($machine -gt 0) { $candidates += $machine }

    # Interactive users' hives that are currently loaded (works as SYSTEM and as the user)
    foreach ($hive in Get-ChildItem -Path 'Registry::HKEY_USERS' -ErrorAction SilentlyContinue | Where-Object { $_.PSChildName -match '^S-1-(5-21|12-1)-[\d-]+$' }) {
        foreach ($sub in 'Software\Policies\Microsoft\Windows\Control Panel\Desktop', 'Control Panel\Desktop') {
            $key = "Registry::HKEY_USERS\$($hive.PSChildName)\$sub"
            $active = Get-AgentRegistryValue $key 'ScreenSaveActive'
            $secure = Get-AgentRegistryValue $key 'ScreenSaverIsSecure'
            $timeout = Get-AgentRegistryValue $key 'ScreenSaveTimeOut'
            if ($null -ne $timeout) {
                if ([string]$active -ne '0' -and [string]$secure -eq '1' -and [int]$timeout -gt 0) { $candidates += [int]$timeout }
                break  # policy key wins over user preference
            }
        }
    }
    if ($candidates.Count -eq 0) { return 0 }
    return ($candidates | Measure-Object -Minimum).Minimum
}

function Get-AgentSecurity {
    $result = @{}
    foreach ($part in @(
            (Invoke-AgentSafely 'BitLocker' { Get-AgentBitLocker } @{ bitlocker_status = 'unknown'; bitlocker_percentage = 0 }),
            (Invoke-AgentSafely 'TPM' { Get-AgentTpm } @{}),
            (Invoke-AgentSafely 'SecureBoot' { Get-AgentSecureBoot } @{}))) {
        foreach ($k in $part.Keys) { $result[$k] = $part[$k] }
    }
    $result.local_admin_accounts = @(Invoke-AgentSafely 'LocalAdmins' { @(Get-AgentLocalAdmins) } @())
    $result.laps_configured = Invoke-AgentSafely 'LAPS' { Test-AgentLaps } $null
    $result.screen_lock_timeout = [int](Invoke-AgentSafely 'ScreenLock' { Get-AgentScreenLockTimeout } 0)
    return $result
}

function Set-AgentScreenLockTimeout {
    param([Parameter(Mandatory)][int]$Seconds)
    $key = 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System'
    Set-ItemProperty -Path $key -Name 'InactivityTimeoutSecs' -Value $Seconds -Type DWord -ErrorAction Stop
    return "Machine inactivity lock set to $Seconds s (applies after sign-out)"
}

Export-ModuleMember -Function Get-AgentSecurity, Get-AgentLocalAdmins, Get-AgentScreenLockTimeout, Set-AgentScreenLockTimeout
