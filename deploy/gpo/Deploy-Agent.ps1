<#
.SYNOPSIS
    Group Policy computer startup script: installs or upgrades the IT Compliance agent from a network share.

.DESCRIPTION
    Runs as SYSTEM at boot. Does nothing when the agent is installed and matches the share's version, so it is safe
    to leave assigned. Reads ServerUrl and RegistrationSecret from deploy.json on the share (see New-AgentShare.ps1).

    The agent is always installed report-only: this script never passes -EnableEnforcement or -AllowCustomScripts.
    Servers are skipped unless -AllowServer is given (domain controllers also need -AllowDomainController), and so
    are Windows versions the agent doesn't support (before Windows 10 / Server 2016).

    Log: %ProgramData%\ITComplianceAgent\deploy.log

.EXAMPLE
    # GPO: Computer Configuration > Policies > Windows Settings > Scripts > Startup > PowerShell Scripts
    #   Script:     \\fileserver\ITComplianceAgent$\Deploy-Agent.ps1
    #   Parameters: -SharePath \\fileserver\ITComplianceAgent$
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$SharePath,
    [switch]$AllowServer,
    [switch]$AllowDomainController
)

$ErrorActionPreference = 'Stop'
$TaskName = 'IT Compliance Agent'
$InstallDir = Join-Path $env:ProgramFiles 'ITComplianceAgent'
$DataDir = Join-Path $env:ProgramData 'ITComplianceAgent'
$LogPath = Join-Path $DataDir 'deploy.log'

function Write-DeployLog([string]$Message) {
    New-Item -ItemType Directory -Path $DataDir -Force | Out-Null
    $line = '{0:yyyy-MM-dd HH:mm:ss} {1}' -f (Get-Date), $Message
    Add-Content -Path $LogPath -Value $line -Encoding UTF8
    Write-Output $line
}

function Get-AgentVersion([string]$Path) {
    if (-not (Test-Path $Path)) { return $null }
    $m = Select-String -Path $Path -Pattern "^\`$AgentVersion\s*=\s*'([^']+)'" | Select-Object -First 1
    if ($m) { return $m.Matches[0].Groups[1].Value }
    return $null
}

$staging = $null
try {
    # 4 = backup DC, 5 = primary DC
    $role = (Get-WmiObject Win32_ComputerSystem).DomainRole
    if ($role -ge 4 -and -not $AllowDomainController) {
        Write-DeployLog 'Domain controller: skipped (pass -AllowDomainController to include it)'
        exit 0
    }
    # 2 = member server, 3 = standalone server
    if ($role -in 2, 3 -and -not $AllowServer) {
        Write-DeployLog 'Server: skipped (pass -AllowServer to include servers)'
        exit 0
    }

    if ([Environment]::OSVersion.Version.Major -lt 10) {
        Write-DeployLog "Windows $([Environment]::OSVersion.Version) is not supported (Windows 10 / Server 2016 or later): skipped"
        exit 0
    }

    $source = Join-Path $SharePath 'agent'
    $shareVersion = Get-AgentVersion (Join-Path $source 'ComplianceAgent.ps1')
    if (-not $shareVersion) { throw "No agent found at $source" }
    $localVersion = Get-AgentVersion (Join-Path $InstallDir 'ComplianceAgent.ps1')
    $task = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
    if ($task -and $localVersion -eq $shareVersion) {
        if ($task.State -ne 'Running') { Start-ScheduledTask -TaskName $TaskName }
        exit 0  # up to date; no log line, so the log only grows when something happens
    }

    $settings = Get-Content -Path (Join-Path $SharePath 'deploy.json') -Raw | ConvertFrom-Json
    if (-not $settings.ServerUrl -or -not $settings.RegistrationSecret) {
        throw 'deploy.json must contain ServerUrl and RegistrationSecret'
    }
    Write-DeployLog "Installing agent $shareVersion (installed: $(if ($localVersion) { $localVersion } else { 'none' })) for $($settings.ServerUrl)"

    # Install from a local copy so a network drop mid-install can't leave a half-copied agent
    $staging = Join-Path $env:SystemRoot ('Temp\ITComplianceAgent-setup-' + [guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Path $staging -Force | Out-Null
    Copy-Item -Path (Join-Path $source '*') -Destination $staging -Recurse -Force

    $installArgs = @{ ServerUrl = [string]$settings.ServerUrl }
    if ($settings.Proxy) { $installArgs.Proxy = [string]$settings.Proxy }
    $env:ITC_REGISTRATION_SECRET = [string]$settings.RegistrationSecret  # read by install.ps1; not on a command line
    try {
        & (Join-Path $staging 'install.ps1') @installArgs *>&1 | ForEach-Object { Write-DeployLog "  $_" }
    } finally {
        Remove-Item Env:\ITC_REGISTRATION_SECRET -ErrorAction SilentlyContinue
    }
    Write-DeployLog "Installed agent $shareVersion"
} catch {
    Write-DeployLog "FAILED: $($_.Exception.Message)"
    exit 1
} finally {
    if ($staging -and (Test-Path $staging)) { Remove-Item -Path $staging -Recurse -Force -ErrorAction SilentlyContinue }
}
