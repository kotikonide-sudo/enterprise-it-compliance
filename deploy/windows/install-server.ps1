<#
.SYNOPSIS
    Installs the compliance server on Windows without Docker: one Python process serving the API and the console
    over HTTPS, run by a SYSTEM scheduled task at startup. Run from an elevated PowerShell inside the repository.
    Safe to re-run (e.g. after pulling new code): secrets and data are kept, migrations are applied.

.EXAMPLE
    # Certificate from your internal CA, exported as .pfx
    .\install-server.ps1 -ServerName compliance.corp.example.com -PfxFile C:\certs\compliance.pfx

.EXAMPLE
    # PEM certificate and key
    .\install-server.ps1 -ServerName compliance.corp.example.com -CertFile server.crt -KeyFile server.key

.EXAMPLE
    # Pilot only: self-signed certificate (endpoints must be told to trust it)
    .\install-server.ps1 -ServerName compliance.corp.example.com -SelfSigned

.EXAMPLE
    # MySQL instead of the default SQLite file
    .\install-server.ps1 -ServerName ... -PfxFile ... -DatabaseUrl 'mysql+pymysql://user:pass@dbhost:3306/it_compliance?charset=utf8mb4'
#>
[CmdletBinding(DefaultParameterSetName = 'Pfx')]
param(
    [Parameter(Mandatory)][string]$ServerName,
    [int]$Port = 443,
    [Parameter(ParameterSetName = 'Pfx')][string]$PfxFile,
    [Parameter(ParameterSetName = 'Pfx')][securestring]$PfxPassword,
    [Parameter(ParameterSetName = 'Pem', Mandatory)][string]$CertFile,
    [Parameter(ParameterSetName = 'Pem', Mandatory)][string]$KeyFile,
    [Parameter(ParameterSetName = 'SelfSigned', Mandatory)][switch]$SelfSigned,
    [string]$DatabaseUrl = '',
    [string]$DataDir = (Join-Path $env:ProgramData 'ITComplianceServer'),
    [string]$PythonExe = 'python',
    [switch]$SkipFrontendBuild
)

$ErrorActionPreference = 'Stop'
$TaskName = 'IT Compliance Server'
$FirewallRule = 'IT Compliance Server (HTTPS)'

function Step([string]$Message) { Write-Host "==> $Message" -ForegroundColor Cyan }
function Invoke-Native {
    # Runs an external program and stops on a non-zero exit code
    param([string]$FilePath, [string[]]$Arguments)
    # Tools like alembic log to stderr; PS 5.1 would turn that into a terminating error under 'Stop'
    $ErrorActionPreference = 'Continue'
    & $FilePath @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$FilePath $($Arguments -join ' ') failed with exit code $LASTEXITCODE" }
}
function Protect-Path([string]$Path) {
    # SYSTEM and Administrators only: the folder holds secrets, the TLS key and (with SQLite) the database
    Invoke-Native icacls.exe @($Path, '/inheritance:r', '/grant:r', '*S-1-5-18:(OI)(CI)F', '*S-1-5-32-544:(OI)(CI)F', '/Q') | Out-Null
}

$principal = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    throw 'Run install-server.ps1 from an elevated (Run as administrator) PowerShell'
}

$os = [Environment]::OSVersion.Version
if ($os -lt [Version]'6.2') { throw 'Windows Server 2012 or later is required' }
if ($os -lt [Version]'10.0') {
    Write-Warning 'This Windows version no longer receives security updates. Host the server on Windows Server 2016 or later as soon as you can.'
}
if ($os -lt [Version]'6.3') {
    Write-Warning 'Python 3.11 officially supports Windows Server 2012 R2 and later, not Server 2012. If Python fails to install or start, upgrade to 2012 R2.'
}

$root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$backend = Join-Path $root 'backend'
$frontend = Join-Path $root 'frontend'
$venvPython = Join-Path $backend '.venv\Scripts\python.exe'
$envFile = Join-Path $DataDir 'server.env'
$certDir = Join-Path $DataDir 'certs'
$origin = if ($Port -eq 443) { "https://$ServerName" } else { "https://${ServerName}:$Port" }

# --- Prerequisites ---
Step 'Checking prerequisites'
$pyVer = & $PythonExe -c 'import struct, sys; print(sys.version_info[0] * 100 + sys.version_info[1], struct.calcsize(chr(80)) * 8)' 2>$null
if (-not $pyVer -or [int]($pyVer -split ' ')[0] -lt 311) {
    throw "Python 3.11+ not found as '$PythonExe'. Install it for all users, or pass -PythonExe."
}
if ((Test-Path (Join-Path $backend 'wheels')) -and $pyVer -ne '311 64') {
    throw "This package bundles dependencies for 64-bit Python 3.11; '$PythonExe' is a different version. Install 64-bit Python 3.11 or pass -PythonExe."
}
if (-not $SkipFrontendBuild -and -not (Get-Command npm.cmd -ErrorAction SilentlyContinue)) {
    throw 'Node.js (npm) not found. Install Node.js 20, or build the package elsewhere with package-server.ps1 and pass -SkipFrontendBuild.'
}

# --- Backend dependencies ---
Step 'Installing backend dependencies'
if (-not (Test-Path $venvPython)) { Invoke-Native $PythonExe @('-m', 'venv', (Join-Path $backend '.venv')) }
$pipArgs = @('-m', 'pip', 'install', '--quiet', '--disable-pip-version-check', '-r', (Join-Path $backend 'requirements.txt'))
$wheels = Join-Path $backend 'wheels'
if (Test-Path $wheels) {
    # Bundled by package-server.ps1: install offline from them
    $pipArgs += @('--no-index', '--find-links', $wheels)
}
Invoke-Native $venvPython $pipArgs

# --- Console build ---
if ($SkipFrontendBuild) {
    if (-not (Test-Path (Join-Path $frontend 'dist\index.html'))) { throw 'frontend\dist\index.html is missing; build the console first' }
} else {
    Step 'Building the console'
    Push-Location $frontend
    try {
        Invoke-Native npm.cmd @('ci', '--no-audit', '--no-fund', '--loglevel=error')
        Invoke-Native npm.cmd @('run', 'build')
    } finally { Pop-Location }
}

# --- Data directory and settings ---
Step "Preparing $DataDir"
New-Item -ItemType Directory -Path $certDir -Force | Out-Null
Protect-Path $DataDir

if (Test-Path $envFile) {
    Write-Host "    Keeping existing settings in $envFile"
} else {
    if (-not $DatabaseUrl) { $DatabaseUrl = 'sqlite:///' + ((Join-Path $DataDir 'compliance.db') -replace '\\', '/') }
    $secret = { & $venvPython -c 'import secrets; print(secrets.token_urlsafe(48))' }
    @(
        '# IT Compliance server settings. Readable by SYSTEM and Administrators only.'
        "DATABASE_URL=$DatabaseUrl"
        "SECRET_KEY=$(& $secret)"
        "AGENT_SECRET=$(& $secret)"
        'ENVIRONMENT=production'
        "CORS_ORIGINS=$origin"
        "FRONTEND_DIST=$((Join-Path $frontend 'dist') -replace '\\', '/')"
        'LOG_LEVEL=INFO'
    ) | Set-Content -Path $envFile -Encoding ASCII
    Write-Host "    Wrote $envFile with newly generated secrets"
}

# --- TLS certificate ---
Step 'Installing the TLS certificate'
$crtOut = Join-Path $certDir 'server.crt'
$keyOut = Join-Path $certDir 'server.key'
# Single quotes only: Windows PowerShell 5.1 strips double quotes from arguments passed to native programs
$pfxToPem = @'
import os, sys
from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat, pkcs12
pw = os.environ.get('PFX_PASSWORD') or None
key, cert, chain = pkcs12.load_key_and_certificates(open(sys.argv[1], 'rb').read(), pw.encode() if pw else None)
if key is None or cert is None:
    sys.exit('The .pfx must contain the certificate and its private key')
with open(sys.argv[2], 'wb') as f:
    f.write(cert.public_bytes(Encoding.PEM) + b''.join(c.public_bytes(Encoding.PEM) for c in chain or []))
with open(sys.argv[3], 'wb') as f:
    f.write(key.private_bytes(Encoding.PEM, PrivateFormat.TraditionalOpenSSL, NoEncryption()))
'@
function Convert-Pfx([string]$Path, [string]$Password) {
    $env:PFX_PASSWORD = $Password  # environment, not the command line, so it doesn't show in process listings
    try { Invoke-Native $venvPython @('-c', $pfxToPem, $Path, $crtOut, $keyOut) }
    finally { Remove-Item Env:\PFX_PASSWORD -ErrorAction SilentlyContinue }
}
# Generated in Python rather than with New-SelfSignedCertificate, which is missing or lacks the options needed on Server 2012
$certScript = @'
import datetime, sys
from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID
name, crt_path, key_path, cer_path = sys.argv[1:5]
key = rsa.generate_private_key(public_exponent=65537, key_size=3072)
subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, name)])
now = datetime.datetime.now(datetime.timezone.utc)
cert = (x509.CertificateBuilder()
        .subject_name(subject).issuer_name(subject).public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(hours=1)).not_valid_after(now + datetime.timedelta(days=730))
        .add_extension(x509.SubjectAlternativeName([x509.DNSName(name)]), critical=False)
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
        .sign(key, hashes.SHA256()))
with open(key_path, 'wb') as f:
    f.write(key.private_bytes(Encoding.PEM, PrivateFormat.TraditionalOpenSSL, NoEncryption()))
with open(crt_path, 'wb') as f:
    f.write(cert.public_bytes(Encoding.PEM))
with open(cer_path, 'wb') as f:
    f.write(cert.public_bytes(Encoding.DER))
'@

if ($SelfSigned) {
    $publicCer = Join-Path $DataDir 'server-public.cer'
    Invoke-Native $venvPython @('-c', $certScript, $ServerName, $crtOut, $keyOut, $publicCer)
    Write-Warning "Self-signed certificate created. Endpoints must trust it: import $publicCer into Trusted Root Certification Authorities (e.g. via Group Policy)."
} elseif ($PSCmdlet.ParameterSetName -eq 'Pem') {
    Copy-Item -Path $CertFile -Destination $crtOut -Force
    Copy-Item -Path $KeyFile -Destination $keyOut -Force
} elseif ($PfxFile) {
    $plain = if ($PfxPassword) {
        [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($PfxPassword))
    } else { '' }
    Convert-Pfx (Resolve-Path $PfxFile).Path $plain
} elseif (-not ((Test-Path $crtOut) -and (Test-Path $keyOut))) {
    throw 'No certificate: pass -PfxFile, -CertFile/-KeyFile or -SelfSigned'
} else {
    Write-Host '    Keeping the existing certificate'
}

# --- Database ---
Step 'Applying database migrations and seeding'
$env:APP_ENV_FILE = $envFile
Push-Location $backend
try {
    Invoke-Native $venvPython @('-m', 'alembic', 'upgrade', 'head')
    # Prints the generated admin password the first time only
    Invoke-Native $venvPython @((Join-Path $root 'scripts\seed_data.py'))
} finally {
    Pop-Location
    Remove-Item Env:\APP_ENV_FILE -ErrorAction SilentlyContinue
}

# --- Service (scheduled task) ---
Step "Registering the '$TaskName' scheduled task"
if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
    Stop-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
}
# Stopping the task does not always end the child Python process, which would keep the port
Get-CimInstance Win32_Process -Filter "Name = 'python.exe'" |
    Where-Object { $_.CommandLine -match 'uvicorn main:app' -and $_.CommandLine -match [regex]::Escape($certDir) } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
$runner = Join-Path $PSScriptRoot 'run-server.ps1'
$action = New-ScheduledTaskAction -Execute 'powershell.exe' `
    -Argument "-NoProfile -NonInteractive -ExecutionPolicy Bypass -File `"$runner`" -DataDir `"$DataDir`" -Port $Port"
$trigger = New-ScheduledTaskTrigger -AtStartup
$taskPrincipal = New-ScheduledTaskPrincipal -UserId 'SYSTEM' -LogonType ServiceAccount -RunLevel Highest
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Principal $taskPrincipal -Settings $settings `
    -Description 'IT Compliance server (API and console over HTTPS)' | Out-Null

if (-not (Get-NetFirewallRule -DisplayName $FirewallRule -ErrorAction SilentlyContinue)) {
    New-NetFirewallRule -DisplayName $FirewallRule -Direction Inbound -Protocol TCP -LocalPort $Port -Action Allow -Profile Domain, Private | Out-Null
}

Start-ScheduledTask -TaskName $TaskName
Step 'Waiting for the server to answer'
# Python rather than curl.exe (absent before Windows 10) or Invoke-WebRequest (no way to skip certificate checks in PS 3/4).
# Certificate checks are skipped because this probe only checks the process is up; the certificate is for $ServerName, not localhost.
$probe = @'
import ssl, sys, urllib.request
try:
    urllib.request.urlopen('https://localhost:' + sys.argv[1] + '/api/health/ready', context=ssl._create_unverified_context(), timeout=5)
except Exception:
    sys.exit(1)
'@
function Test-Ready {
    $ErrorActionPreference = 'Continue'
    & $venvPython -c $probe $Port 2>$null
    $LASTEXITCODE -eq 0
}
$healthy = $false
for ($i = 0; $i -lt 30 -and -not $healthy; $i++) {
    Start-Sleep -Seconds 2
    $healthy = Test-Ready
}
if (-not $healthy) {
    throw "Server did not become ready. See $(Join-Path $DataDir 'logs\server.err.log')"
}

Write-Host ''
Write-Host "Server is running at $origin" -ForegroundColor Green
Write-Host "  Console:        $origin  (sign in as 'admin'; the password was printed above on first install)"
Write-Host "  Settings, data: $DataDir"
Write-Host "  Logs:           $(Join-Path $DataDir 'logs')"
Write-Host "  Agent secret:   (Get-Content '$envFile' | Select-String '^AGENT_SECRET=').Line.Substring(13)"
Write-Host "  Install agents: agent\install.ps1 -ServerUrl $origin -RegistrationSecret <agent secret>"
