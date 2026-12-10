<#
.SYNOPSIS
    Restarts the domain computers that don't have the agent yet, so the Deploy-Agent.ps1 startup script installs it.

.DESCRIPTION
    Finds enabled Windows 10/11 computer accounts in the given OUs that signed in to the domain recently, skips the
    ones that already have the agent or don't answer, and schedules a restart on the rest with a warning to the
    signed-in user. Run it elevated as a domain admin (it reads \\PC\C$ and uses shutdown /m). No RSAT needed.

    Use -WhatIf first to see what it would do. Without -WhatIf or -Confirm:$false it asks before each PC.
    A scheduled restart can be cancelled before it happens with: shutdown /a /m \\PC

.EXAMPLE
    # Dry run: which PCs would restart
    .\Restart-MissingAgents.ps1 -WhatIf -OU 'OU=Workstations,DC=corp,DC=example,DC=com','OU=Laptops,DC=corp,DC=example,DC=com'

.EXAMPLE
    # Restart them at 20:00 today, users warned until then
    .\Restart-MissingAgents.ps1 -OU 'OU=Workstations,DC=corp,DC=example,DC=com' -At '20:00' -Confirm:$false
#>
[CmdletBinding(SupportsShouldProcess, ConfirmImpact = 'High')]
param(
    [Parameter(Mandatory)][string[]]$OU,
    # Only computers that signed in to the domain within this many days (older ones are probably gone)
    [int]$ActiveDays = 14,
    # When to restart: a time today (e.g. '20:00'); default is 10 minutes from now
    [string]$At,
    [string]$Message = 'IT maintenance: this PC will restart to install the IT compliance agent. Please save your work.',
    [string[]]$Exclude = @(),
    [string]$AgentPath = 'C$\Program Files\ITComplianceAgent\ComplianceAgent.ps1',
    [string]$LogPath = (Join-Path (Get-Location) "restart-missing-agents-$(Get-Date -Format yyyyMMdd-HHmm).csv")
)

$ErrorActionPreference = 'Stop'

if ($At) {
    $when = [datetime]::Parse($At)
    if ($when -le (Get-Date)) { throw "-At $At is in the past" }
} else {
    $when = (Get-Date).AddMinutes(10)
}
$delay = [int][math]::Ceiling(($when - (Get-Date)).TotalSeconds)
if ($delay -gt 315360000) { throw '-At is too far ahead' }

$cutoff = (Get-Date).AddDays(-$ActiveDays).ToFileTimeUtc()
$filter = "(&(objectCategory=computer)(operatingSystem=Windows 1*)(!userAccountControl:1.2.840.113556.1.4.803:=2)" +
          "(lastLogonTimestamp>=$cutoff))"
$names = foreach ($base in $OU) {
    $searcher = New-Object DirectoryServices.DirectorySearcher([ADSI]"LDAP://$base", $filter, @('dNSHostName', 'name'))
    $searcher.PageSize = 500
    foreach ($r in $searcher.FindAll()) {
        if ($r.Properties.dnshostname.Count) { [string]$r.Properties.dnshostname[0] } else { [string]$r.Properties.name[0] }
    }
}
$names = $names | Sort-Object -Unique | Where-Object { ($_ -split '\.')[0] -notin $Exclude -and $_ -notin $Exclude }
Write-Host "$(@($names).Count) active Windows 10/11 computers in scope; restart at $($when.ToString('yyyy-MM-dd HH:mm'))"

function Test-Agent([string]$Computer) {
    try { if (Test-Path "\\$Computer\$AgentPath") { 'yes' } else { 'no' } } catch { 'no access' }
}

$results = foreach ($pc in $names) {
    $short = ($pc -split '\.')[0]
    $agent = $null
    $status = if (-not (Test-Connection -ComputerName $pc -Count 1 -Quiet)) {
        'offline'
    } elseif (($agent = Test-Agent $pc) -eq 'yes') {
        'has agent'
    } elseif ($agent -eq 'no access') {
        'no admin access (run as domain admin)'
    } elseif ($PSCmdlet.ShouldProcess($short, "restart at $($when.ToString('HH:mm'))")) {
        $out = & shutdown.exe /r /f /t $delay /d p:4:1 /c $Message /m "\\$pc" 2>&1
        if ($LASTEXITCODE -eq 0) { 'restart scheduled' } else { "failed: $out" }
    } else {
        'would restart'
    }
    Write-Host ("{0,-20} {1}" -f $short, $status)
    [pscustomobject]@{ Computer = $short; Status = $status }
}

$results | Export-Csv -Path $LogPath -NoTypeInformation -Encoding UTF8 -WhatIf:$false
Write-Host ''
$results | Group-Object Status | ForEach-Object { Write-Host ("{0,-20} {1}" -f $_.Name, $_.Count) }
Write-Host "Saved to $LogPath"
