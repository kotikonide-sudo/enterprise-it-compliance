<#
.SYNOPSIS
    Removes the IT Compliance agent. Run from an elevated PowerShell.
    Settings the agent enforced (USB block, firewall, screen lock) are left as they are.
    Decommission the endpoint in the console to revoke its token on the server side.
#>
[CmdletBinding()]
param(
    [string]$InstallDir = (Join-Path $env:ProgramFiles 'ITComplianceAgent'),
    [string]$DataDir = (Join-Path $env:ProgramData 'ITComplianceAgent'),
    [switch]$KeepData
)

$ErrorActionPreference = 'Stop'
$principal = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    throw 'Run uninstall.ps1 from an elevated (Run as administrator) PowerShell'
}

$TaskName = 'IT Compliance Agent'
if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
    Stop-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
    Write-Host 'Scheduled task removed'
}
# Running from inside the install dir would lock it; copy-out callers are fine
if (Test-Path $InstallDir) { Remove-Item -Path $InstallDir -Recurse -Force; Write-Host "Removed $InstallDir" }
if (-not $KeepData -and (Test-Path $DataDir)) { Remove-Item -Path $DataDir -Recurse -Force; Write-Host "Removed $DataDir" }
Write-Host 'Agent uninstalled.'
