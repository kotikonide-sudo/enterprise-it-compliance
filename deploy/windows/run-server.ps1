<#
.SYNOPSIS
    Runs the compliance server (API + console) over HTTPS. Started by the "IT Compliance Server" scheduled task;
    install-server.ps1 sets it up. Settings come from <DataDir>\server.env.
#>
[CmdletBinding()]
param(
    [string]$DataDir = (Join-Path $env:ProgramData 'ITComplianceServer'),
    [int]$Port = 443
)

$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$python = Join-Path $root 'backend\.venv\Scripts\python.exe'
$logDir = Join-Path $DataDir 'logs'
if (-not (Test-Path $logDir)) { New-Item -ItemType Directory -Path $logDir -Force | Out-Null }

# Keep the previous run's logs for diagnosing a crash
foreach ($name in 'server.log', 'server.err.log') {
    $log = Join-Path $logDir $name
    if (Test-Path $log) { Move-Item -Path $log -Destination "$log.1" -Force }
}

$env:APP_ENV_FILE = Join-Path $DataDir 'server.env'
$certs = Join-Path $DataDir 'certs'
$uvicornArgs = @(
    '-m', 'uvicorn', 'main:app', '--host', '0.0.0.0', '--port', $Port,
    '--ssl-certfile', "`"$(Join-Path $certs 'server.crt')`"", '--ssl-keyfile', "`"$(Join-Path $certs 'server.key')`"",
    '--no-server-header',
    # Nothing sits in front of this process, so forwarding headers are client-controlled (uvicorn trusts 127.0.0.1 by default)
    '--no-proxy-headers'
)
# One process on purpose: the scheduled jobs run in-process and extra workers would duplicate them
$proc = Start-Process -FilePath $python -ArgumentList $uvicornArgs -WorkingDirectory (Join-Path $root 'backend') `
    -RedirectStandardOutput (Join-Path $logDir 'server.log') -RedirectStandardError (Join-Path $logDir 'server.err.log') `
    -NoNewWindow -PassThru -Wait
# Non-zero exit lets Task Scheduler's restart-on-failure bring it back
exit $proc.ExitCode
