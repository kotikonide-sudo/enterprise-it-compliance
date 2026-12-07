<#
.SYNOPSIS
    Runs the compliance server for this machine only: API and console on http://localhost:8000, using backend\.env
    and its database. Started at sign-in by the task install-local.ps1 creates.
#>
[CmdletBinding()]
param([int]$Port = 8000)

$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$backend = Join-Path $root 'backend'
$logDir = Join-Path $backend 'logs'
if (-not (Test-Path $logDir)) { New-Item -ItemType Directory -Path $logDir -Force | Out-Null }

foreach ($name in 'server.log', 'server.err.log') {
    $log = Join-Path $logDir $name
    if (Test-Path $log) { Move-Item -Path $log -Destination "$log.1" -Force }
}

# Environment variables take precedence over backend\.env
$env:FRONTEND_DIST = Join-Path $root 'frontend\dist'
$uvicornArgs = @(
    # Loopback only: plain HTTP is acceptable because nothing leaves this machine
    '-m', 'uvicorn', 'main:app', '--host', '127.0.0.1', '--port', $Port, '--no-server-header', '--no-proxy-headers'
)
$proc = Start-Process -FilePath (Join-Path $backend '.venv\Scripts\python.exe') -ArgumentList $uvicornArgs `
    -WorkingDirectory $backend -RedirectStandardOutput (Join-Path $logDir 'server.log') `
    -RedirectStandardError (Join-Path $logDir 'server.err.log') -NoNewWindow -PassThru -Wait
exit $proc.ExitCode
