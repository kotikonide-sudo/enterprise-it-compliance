<#
.SYNOPSIS
    Keeps the compliance server running on this machine for the current user: starts it at sign-in on
    http://localhost:8000 (API and console), using backend\.env and its existing database. No admin rights needed, and
    nothing is reachable from the network. For a real server use install-server.ps1.

.EXAMPLE
    .\install-local.ps1              # set up and start
    .\install-local.ps1 -Uninstall   # stop and remove the task (data is kept)
#>
[CmdletBinding()]
param(
    [int]$Port = 8000,
    [switch]$Uninstall
)

$ErrorActionPreference = 'Stop'
$TaskName = 'IT Compliance (local)'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$backend = Join-Path $root 'backend'

function Stop-LocalServer {
    if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
        Stop-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
    }
    # Stopping the task does not always end the child Python process, which would keep the port
    Get-CimInstance Win32_Process -Filter "Name = 'python.exe'" |
        Where-Object { $_.CommandLine -match 'uvicorn main:app' -and $_.CommandLine -match "--port $Port\b" -and
            $_.ExecutablePath -like "$backend\*" } |
        ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
}

if ($Uninstall) {
    Stop-LocalServer
    if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
        Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
    }
    Write-Host "Removed the '$TaskName' task. The database in backend\ is kept."
    return
}

if (-not (Test-Path (Join-Path $backend '.venv\Scripts\python.exe'))) { throw 'backend\.venv is missing; see docs\INSTALLATION.md' }
if (-not (Test-Path (Join-Path $backend '.env'))) { throw 'backend\.env is missing; see docs\INSTALLATION.md' }
if (-not (Test-Path (Join-Path $root 'frontend\dist\index.html'))) {
    Write-Host '==> Building the console' -ForegroundColor Cyan
    Push-Location (Join-Path $root 'frontend')
    try {
        & npm.cmd run build
        if ($LASTEXITCODE -ne 0) { throw 'npm run build failed' }
    } finally { Pop-Location }
}

Stop-LocalServer
if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
}
$user = "$env:USERDOMAIN\$env:USERNAME"
$runner = Join-Path $PSScriptRoot 'run-local.ps1'
$action = New-ScheduledTaskAction -Execute 'powershell.exe' `
    -Argument "-NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$runner`" -Port $Port"
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $user
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Principal $principal -Settings $settings `
    -Description 'IT Compliance server for this machine (http://localhost)' | Out-Null
Start-ScheduledTask -TaskName $TaskName

$url = "http://localhost:$Port"
$ready = $false
for ($i = 0; $i -lt 30 -and -not $ready; $i++) {
    Start-Sleep -Seconds 2
    try { $ready = (Invoke-WebRequest -UseBasicParsing "$url/api/health/ready" -TimeoutSec 5).StatusCode -eq 200 } catch { }
}
if (-not $ready) { throw "Server did not become ready. See $(Join-Path $backend 'logs\server.err.log')" }
Write-Host "Running at $url. It starts by itself when you sign in. Logs: $(Join-Path $backend 'logs')" -ForegroundColor Green
