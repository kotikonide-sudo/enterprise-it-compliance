<#
.SYNOPSIS
    Stops and removes the compliance server's scheduled task and firewall rule. Run elevated.
    Data, settings and certificates in the data directory are kept unless -RemoveData is given.
#>
[CmdletBinding()]
param(
    [string]$DataDir = (Join-Path $env:ProgramData 'ITComplianceServer'),
    [switch]$RemoveData
)

$ErrorActionPreference = 'Stop'
$principal = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    throw 'Run uninstall-server.ps1 from an elevated (Run as administrator) PowerShell'
}

$TaskName = 'IT Compliance Server'
if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
    Stop-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
    Write-Host 'Scheduled task removed'
}
# Stopping the task does not always end the child Python process
Get-CimInstance Win32_Process -Filter "Name = 'python.exe'" |
    Where-Object { $_.CommandLine -match 'uvicorn main:app' -and $_.CommandLine -match [regex]::Escape((Join-Path $DataDir 'certs')) } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force; Write-Host "Stopped server process $($_.ProcessId)" }

Get-NetFirewallRule -DisplayName 'IT Compliance Server (HTTPS)' -ErrorAction SilentlyContinue | Remove-NetFirewallRule

if ($RemoveData) {
    if (Test-Path $DataDir) { Remove-Item -Path $DataDir -Recurse -Force; Write-Host "Removed $DataDir (database, settings, certificates)" }
} else {
    Write-Host "Kept $DataDir. Re-running install-server.ps1 reuses it; pass -RemoveData to delete it."
}
