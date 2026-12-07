# BitLocker and TPM status for the system drive.

Import-Module (Join-Path $PSScriptRoot 'Common.psm1')

function Get-AgentBitLocker {
    $drive = $env:SystemDrive
    try {
        $v = Get-BitLockerVolume -MountPoint $drive -ErrorAction Stop
        $volume = [string]$v.VolumeStatus
        $protection = [string]$v.ProtectionStatus
        $status = switch ($volume) {
            'FullyEncrypted'        { if ($protection -eq 'On') { 'encrypted' } else { 'suspended' } }
            'EncryptionInProgress'  { 'encrypting' }
            'EncryptionPaused'      { 'encrypting' }
            'FullyDecrypted'        { 'decrypted' }
            'DecryptionInProgress'  { 'decrypted' }
            default                 { 'unknown' }
        }
        return @{
            bitlocker_status     = $status
            bitlocker_percentage = [int]$v.EncryptionPercentage
            encryption_method    = if ([string]$v.EncryptionMethod -ne 'None') { [string]$v.EncryptionMethod } else { $null }
        }
    } catch {
        # Standard users can't call Get-BitLockerVolume, but Explorer's protection property is readable
        Write-AgentLog -Level DEBUG -Message "Get-BitLockerVolume unavailable ($($_.Exception.Message)); using shell property"
        $shell = New-Object -ComObject Shell.Application
        $value = $shell.NameSpace(17).ParseName($drive).ExtendedProperty('System.Volume.BitLockerProtection')
        # 1 = on, 2 = off, 3 = encrypting, 4 = decrypting, 5 = suspended, 6 = on (locked)
        $status = switch ([int]$value) { 1 { 'encrypted' } 6 { 'encrypted' } 3 { 'encrypting' } 5 { 'suspended' } 2 { 'decrypted' } 4 { 'decrypted' } default { 'unknown' } }
        return @{
            bitlocker_status     = $status
            bitlocker_percentage = if ($status -eq 'encrypted' -or $status -eq 'suspended') { 100 } else { 0 }
            encryption_method    = $null
        }
    }
}

function Get-AgentTpm {
    try {
        $tpm = Get-Tpm -ErrorAction Stop
        # Non-elevated, Get-Tpm returns an object with empty properties instead of failing
        if ($null -eq $tpm.TpmPresent) { return @{ tpm_present = $null; tpm_enabled = $null; tpm_version = $null } }
        $version = $null
        try {
            $wmi = Get-CimInstance -Namespace root/cimv2/Security/MicrosoftTpm -ClassName Win32_Tpm -ErrorAction Stop
            $version = ([string]$wmi.SpecVersion).Split(',')[0].Trim()
        } catch { }
        return @{ tpm_present = [bool]$tpm.TpmPresent; tpm_enabled = [bool]($tpm.TpmReady -or $tpm.TpmEnabled); tpm_version = $version }
    } catch {
        # Requires elevation; report unknown rather than "absent"
        return @{ tpm_present = $null; tpm_enabled = $null; tpm_version = $null }
    }
}

function Resume-AgentBitLocker {
    Resume-BitLocker -MountPoint $env:SystemDrive -ErrorAction Stop | Out-Null
    return 'BitLocker protection resumed'
}

function Enable-AgentBitLocker {
    # Turning on encryption must escrow a recovery key first (AD/Entra ID); doing it blindly risks data loss.
    throw 'Enabling BitLocker requires recovery-key escrow; deploy it with Intune or Group Policy'
}

Export-ModuleMember -Function Get-AgentBitLocker, Get-AgentTpm, Resume-AgentBitLocker, Enable-AgentBitLocker
