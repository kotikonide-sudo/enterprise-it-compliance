<#
.SYNOPSIS
    Builds a zip to install the server from on a machine that can't build it itself (e.g. Windows Server 2012, where
    Node.js 20 isn't supported, or a server without internet access). Run on a workstation with Node.js 20 and Python.

    The zip holds the backend, the built console, the agent, scripts and docs, plus (unless -NoWheels) every Python
    dependency as a wheel for 64-bit Python 3.11, which install-server.ps1 installs offline. On the server, extract it
    to e.g. C:\ITCompliance and run deploy\windows\install-server.ps1 with -SkipFrontendBuild.

.EXAMPLE
    .\package-server.ps1                     # writes it-compliance-server-<date>.zip in the current folder
#>
[CmdletBinding()]
param(
    [string]$OutFile = (Join-Path (Get-Location) "it-compliance-server-$(Get-Date -Format yyyyMMdd).zip"),
    [string]$PythonExe = 'python',
    [switch]$NoWheels
)

$ErrorActionPreference = 'Stop'
function Step([string]$Message) { Write-Host "==> $Message" -ForegroundColor Cyan }
function Invoke-Native {
    param([string]$FilePath, [string[]]$Arguments)
    $ErrorActionPreference = 'Continue'
    & $FilePath @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$FilePath $($Arguments -join ' ') failed with exit code $LASTEXITCODE" }
}

$root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$stage = Join-Path ([IO.Path]::GetTempPath()) "itc-package-$([Guid]::NewGuid().ToString('N'))"

Step 'Building the console'
Push-Location (Join-Path $root 'frontend')
try {
    Invoke-Native npm.cmd @('ci', '--no-audit', '--no-fund', '--loglevel=error')
    Invoke-Native npm.cmd @('run', 'build')
} finally { Pop-Location }

try {
    Step 'Copying files'
    # Local settings, databases, virtualenvs and the agent's local config (it holds a real secret) stay behind
    $excludeDirs = @('.venv', 'node_modules', '__pycache__', '.pytest_cache', 'certs')
    $excludeFiles = @('.env', '*.db', '*.db-*', '*.db.*', '*.pyc', 'agent.local.json')
    foreach ($dir in 'backend', 'agent', 'deploy', 'scripts', 'docs') {
        & robocopy.exe (Join-Path $root $dir) (Join-Path $stage $dir) /E /NFL /NDL /NJH /NJS /NP `
            /XD @excludeDirs /XF @excludeFiles | Out-Null
        if ($LASTEXITCODE -ge 8) { throw "Copying $dir failed (robocopy exit code $LASTEXITCODE)" }
    }
    & robocopy.exe (Join-Path $root 'frontend\dist') (Join-Path $stage 'frontend\dist') /E /NFL /NDL /NJH /NJS /NP | Out-Null
    if ($LASTEXITCODE -ge 8) { throw "Copying frontend\dist failed (robocopy exit code $LASTEXITCODE)" }
    Copy-Item (Join-Path $root 'README.md') $stage

    if (-not $NoWheels) {
        Step 'Downloading Python dependencies for 64-bit Python 3.11'
        Invoke-Native $PythonExe @('-m', 'pip', 'download', '--quiet', '--disable-pip-version-check',
            '--only-binary=:all:', '--platform', 'win_amd64', '--python-version', '3.11', '--implementation', 'cp',
            '-r', (Join-Path $root 'backend\requirements.txt'), '-d', (Join-Path $stage 'backend\wheels'))
    }

    Step "Writing $OutFile"
    if (Test-Path $OutFile) { Remove-Item $OutFile -Force }
    Compress-Archive -Path (Join-Path $stage '*') -DestinationPath $OutFile
} finally {
    if (Test-Path $stage) { Remove-Item $stage -Recurse -Force }
}

$size = [Math]::Round((Get-Item $OutFile).Length / 1MB, 1)
Write-Host ''
Write-Host "Package ready: $OutFile ($size MB)" -ForegroundColor Green
Write-Host '  On the server: extract it to e.g. C:\ITCompliance (right-click > Extract All), then from an elevated PowerShell:'
Write-Host '  cd C:\ITCompliance\deploy\windows; .\install-server.ps1 -ServerName <name> -PfxFile <pfx> -SkipFrontendBuild'
