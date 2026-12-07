<#
.SYNOPSIS
    Installs the IT Compliance agent as a SYSTEM scheduled task. Run from an elevated PowerShell.

.EXAMPLE
    .\install.ps1 -ServerUrl https://compliance.corp.example.com -RegistrationSecret '<AGENT_SECRET>'

.EXAMPLE
    # Allow the agent to remediate enforce-mode policies and run remote actions
    .\install.ps1 -ServerUrl https://compliance.corp.example.com -RegistrationSecret '<secret>' -EnableEnforcement
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$ServerUrl,
    # Or set ITC_REGISTRATION_SECRET, which keeps the secret off the command line (used by deploy\gpo\Deploy-Agent.ps1)
    [string]$RegistrationSecret = $env:ITC_REGISTRATION_SECRET,
    [string]$InstallDir = (Join-Path $env:ProgramFiles 'ITComplianceAgent'),
    [string]$DataDir = (Join-Path $env:ProgramData 'ITComplianceAgent'),
    [string]$Proxy = 'system',
    [string]$AssetTag = '',
    [switch]$EnableEnforcement,
    [switch]$AllowCustomScripts
)

$ErrorActionPreference = 'Stop'
$TaskName = 'IT Compliance Agent'

$principal = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    throw 'Run install.ps1 from an elevated (Run as administrator) PowerShell'
}
if (-not $RegistrationSecret) { throw 'Pass -RegistrationSecret or set ITC_REGISTRATION_SECRET' }
if ($ServerUrl -notmatch '^https?://') { throw 'ServerUrl must start with http:// or https://' }
if ($ServerUrl -match '^http://' -and $ServerUrl -notmatch '^http://(localhost|127\.0\.0\.1)') {
    Write-Warning 'ServerUrl is plain HTTP: the agent token will travel unencrypted. Use HTTPS in production.'
}

# Stop a running instance before replacing files
if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
    Stop-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
}

Write-Host "Copying agent to $InstallDir"
New-Item -ItemType Directory -Path $InstallDir, (Join-Path $InstallDir 'modules') -Force | Out-Null
Copy-Item -Path (Join-Path $PSScriptRoot 'ComplianceAgent.ps1'), (Join-Path $PSScriptRoot 'AgentConfig.ps1'), (Join-Path $PSScriptRoot 'uninstall.ps1') -Destination $InstallDir -Force
Copy-Item -Path (Join-Path $PSScriptRoot 'modules\*.psm1') -Destination (Join-Path $InstallDir 'modules') -Force
# Files downloaded from the internet carry Mark-of-the-Web, which RemoteSigned would block
Get-ChildItem -Path $InstallDir -Recurse -File | Unblock-File

New-Item -ItemType Directory -Path $DataDir -Force | Out-Null
$configPath = Join-Path $DataDir 'agent.json'
$config = [ordered]@{
    ServerUrl              = $ServerUrl.TrimEnd('/')
    RegistrationSecret     = $RegistrationSecret
    CheckinIntervalSeconds = 300
    EnforcementEnabled     = [bool]$EnableEnforcement
    AllowCustomScripts     = [bool]$AllowCustomScripts
    Proxy                  = $Proxy
    UpdateScanHours        = 6
    SoftwareInventoryHours = 24
    RequestTimeoutSeconds  = 60
    DataDir                = $DataDir
    LogLevel               = 'INFO'
    AssetTag               = $AssetTag
}
ConvertTo-Json -InputObject $config | Set-Content -Path $configPath -Encoding UTF8

# The config holds the registration secret and state holds the API token: SYSTEM and Administrators only
$acl = New-Object Security.AccessControl.DirectorySecurity
$acl.SetAccessRuleProtection($true, $false)
foreach ($sid in 'S-1-5-18', 'S-1-5-32-544') {
    $id = New-Object Security.Principal.SecurityIdentifier($sid)
    $acl.AddAccessRule((New-Object Security.AccessControl.FileSystemAccessRule($id, 'FullControl', 'ContainerInherit,ObjectInherit', 'None', 'Allow')))
}
Set-Acl -Path $DataDir -AclObject $acl

$psArgs = "-NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$InstallDir\ComplianceAgent.ps1`" -ConfigPath `"$configPath`""
$action = New-ScheduledTaskAction -Execute "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe" -Argument $psArgs
$trigger = New-ScheduledTaskTrigger -AtStartup
$settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) `
    -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew
$taskPrincipal = New-ScheduledTaskPrincipal -UserId 'SYSTEM' -LogonType ServiceAccount -RunLevel Highest
Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Settings $settings -Principal $taskPrincipal `
    -Description 'Reports device compliance to the IT Compliance server' | Out-Null
Start-ScheduledTask -TaskName $TaskName

Write-Host ""
Write-Host "Installed. The agent is running as SYSTEM and will register with $ServerUrl."
Write-Host "  Enforcement: $(if ($EnableEnforcement) { 'ENABLED - enforce-mode policies will change this device' } else { 'disabled (report only)' })"
Write-Host "  Log:         $DataDir\logs\agent.log"
