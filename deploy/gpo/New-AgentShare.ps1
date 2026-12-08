<#
.SYNOPSIS
    Creates the network share that Deploy-Agent.ps1 installs the agent from. Run once, elevated, on a file server.

.DESCRIPTION
    Copies the agent and Deploy-Agent.ps1 into -Path, writes deploy.json (server URL and registration secret) and
    shares the folder. Only domain computers can read it, because deploy.json holds the registration secret: the
    folder is not in SYSVOL, which every domain user can read. Run it again after upgrading the agent; endpoints pick
    up the new version at their next boot.

.EXAMPLE
    .\New-AgentShare.ps1 -Path D:\Shares\ITComplianceAgent -ServerUrl https://compliance.corp.example.com `
        -RegistrationSecret '<AGENT_SECRET from backend\.env>'
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Path,
    [Parameter(Mandatory)][string]$ServerUrl,
    [Parameter(Mandatory)][string]$RegistrationSecret,
    # Hidden share ($) so it doesn't show up when browsing the server
    [string]$ShareName = 'ITComplianceAgent$',
    [string]$Proxy = 'system',
    # Who may read the share. Name it explicitly on non-English domains, where the group name is translated
    [string]$ReaderGroup = "$env:USERDOMAIN\Domain Computers"
)

$ErrorActionPreference = 'Stop'

$principal = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    throw 'Run New-AgentShare.ps1 from an elevated (Run as administrator) PowerShell'
}
if ($ServerUrl -notmatch '^https://') {
    throw 'ServerUrl must be https:// (agents on other machines would otherwise send their tokens unencrypted)'
}
$Path = [IO.Path]::GetFullPath($Path)
try {
    $readerSid = (New-Object Security.Principal.NTAccount($ReaderGroup)).Translate([Security.Principal.SecurityIdentifier])
} catch {
    throw "Group '$ReaderGroup' not found. Signed in with a local account? Pass the domain group, e.g. -ReaderGroup 'CORP\Domain Computers'"
}

$repo = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$agentSource = Join-Path $repo 'agent'
if (-not (Test-Path (Join-Path $agentSource 'install.ps1'))) { throw "Agent not found at $agentSource" }

# NTFS before anything is copied: SYSTEM and Administrators full control, domain computers read, nothing inherited
New-Item -ItemType Directory -Path $Path -Force | Out-Null
$acl = New-Object Security.AccessControl.DirectorySecurity
$acl.SetAccessRuleProtection($true, $false)
$inherit = 'ContainerInherit,ObjectInherit'
foreach ($sid in 'S-1-5-18', 'S-1-5-32-544') {
    $id = New-Object Security.Principal.SecurityIdentifier($sid)
    $acl.AddAccessRule((New-Object Security.AccessControl.FileSystemAccessRule($id, 'FullControl', $inherit, 'None', 'Allow')))
}
$acl.AddAccessRule((New-Object Security.AccessControl.FileSystemAccessRule($readerSid, 'ReadAndExecute', $inherit, 'None', 'Allow')))
Set-Acl -Path $Path -AclObject $acl

Write-Host "Copying agent to $Path"
$agentTarget = Join-Path $Path 'agent'
if (Test-Path $agentTarget) { Remove-Item -Path $agentTarget -Recurse -Force }  # drop files removed upstream
New-Item -ItemType Directory -Path $agentTarget -Force | Out-Null
foreach ($item in 'ComplianceAgent.ps1', 'AgentConfig.ps1', 'install.ps1', 'uninstall.ps1', 'modules') {
    Copy-Item -Path (Join-Path $agentSource $item) -Destination $agentTarget -Recurse -Force
}
Copy-Item -Path (Join-Path $PSScriptRoot 'Deploy-Agent.ps1') -Destination $Path -Force
Get-ChildItem -Path $Path -Recurse -File | Unblock-File

ConvertTo-Json -InputObject ([ordered]@{ ServerUrl = $ServerUrl.TrimEnd('/'); RegistrationSecret = $RegistrationSecret; Proxy = $Proxy }) |
    Set-Content -Path (Join-Path $Path 'deploy.json') -Encoding UTF8

# Shares are read from the registry and made with net share: the SMB cmdlets need WMI, which is broken on some servers
$shareInfo = (Get-ItemProperty -Path 'HKLM:\SYSTEM\CurrentControlSet\Services\LanmanServer\Shares' -ErrorAction SilentlyContinue).$ShareName
$existingPath = ($shareInfo | Where-Object { $_ -like 'Path=*' }) -replace '^Path=', ''
if ($existingPath -and $existingPath.TrimEnd('\') -ne $Path.TrimEnd('\')) { throw "Share $ShareName already exists for $existingPath" }
if (-not $existingPath) {
    $admins = (New-Object Security.Principal.SecurityIdentifier('S-1-5-32-544')).Translate([Security.Principal.NTAccount]).Value
    & net.exe share "$ShareName=$Path" "/GRANT:$ReaderGroup,READ" "/GRANT:$admins,FULL" '/REMARK:IT Compliance agent install' | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "net share failed (exit $LASTEXITCODE): share $ShareName was not created" }
}

$unc = "\\$([System.Net.Dns]::GetHostEntry($env:COMPUTERNAME).HostName)\$ShareName"
$version = (Select-String -Path (Join-Path $agentTarget 'ComplianceAgent.ps1') -Pattern "^\`$AgentVersion\s*=\s*'([^']+)'").Matches[0].Groups[1].Value
Write-Host ""
Write-Host "Share ready: $unc (agent $version, readable by $ReaderGroup)"
Write-Host "In the GPO linked to your pilot OU:"
Write-Host "  Computer Configuration > Policies > Windows Settings > Scripts (Startup/Shutdown) > Startup > PowerShell Scripts"
Write-Host "    Script:     $unc\Deploy-Agent.ps1"
Write-Host "    Parameters: -SharePath $unc"
