# Shared helpers for all agent modules: logging, date formatting, safe execution, registry access.
# Every collector module imports this. Windows PowerShell 5.1 compatible.

$script:LogFile = $null
$script:LogLevel = 'INFO'
$script:EchoToHost = $false
$script:Levels = @{ DEBUG = 0; INFO = 1; WARN = 2; ERROR = 3 }
$script:MaxLogBytes = 5MB

function Initialize-AgentLog {
    param([string]$Path, [string]$Level = 'INFO', [switch]$EchoToHost)
    $dir = Split-Path -Parent $Path
    if (-not (Test-Path $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null }
    $script:LogFile = $Path
    if ($script:Levels.ContainsKey($Level.ToUpper())) { $script:LogLevel = $Level.ToUpper() }
    $script:EchoToHost = [bool]$EchoToHost
}

function Write-AgentLog {
    param(
        [ValidateSet('DEBUG', 'INFO', 'WARN', 'ERROR')][string]$Level = 'INFO',
        [Parameter(Mandatory)][string]$Message
    )
    if ($script:Levels[$Level] -lt $script:Levels[$script:LogLevel]) { return }
    $line = '{0} [{1}] {2}' -f (Get-Date).ToUniversalTime().ToString('yyyy-MM-dd HH:mm:ss'), $Level, $Message
    if ($script:EchoToHost) {
        $color = @{ DEBUG = 'DarkGray'; INFO = 'Gray'; WARN = 'Yellow'; ERROR = 'Red' }[$Level]
        Write-Host $line -ForegroundColor $color
    }
    if (-not $script:LogFile) { return }
    try {
        if ((Test-Path $script:LogFile) -and (Get-Item $script:LogFile).Length -gt $script:MaxLogBytes) {
            Move-Item -Path $script:LogFile -Destination "$($script:LogFile).1" -Force
        }
        Add-Content -Path $script:LogFile -Value $line -Encoding UTF8
    } catch {
        # Logging must never take the agent down
    }
}

function ConvertTo-AgentDate {
    <# Naive-UTC ISO 8601 string, which is what the server stores. $null for empty / sentinel dates. #>
    param($Value)
    if ($null -eq $Value -or $Value -eq '') { return $null }
    try { $dt = [datetime]$Value } catch { return $null }
    if ($dt.Year -le 1601) { return $null }
    return $dt.ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ss')
}

function ConvertTo-AgentDateOnly {
    param($Value)
    if ($null -eq $Value -or $Value -eq '') { return $null }
    $s = [string]$Value
    # Registry InstallDate is usually yyyyMMdd
    if ($s -match '^\d{8}$') {
        try { return [datetime]::ParseExact($s, 'yyyyMMdd', [Globalization.CultureInfo]::InvariantCulture).ToString('yyyy-MM-dd') } catch { return $null }
    }
    try { return ([datetime]$Value).ToString('yyyy-MM-dd') } catch { return $null }
}

function Invoke-AgentSafely {
    <# Run a collector; log and return $Default instead of failing the whole check-in. #>
    param([Parameter(Mandatory)][string]$Name, [Parameter(Mandatory)][scriptblock]$ScriptBlock, $Default = $null)
    try {
        $sw = [Diagnostics.Stopwatch]::StartNew()
        $result = & $ScriptBlock
        Write-AgentLog -Level DEBUG -Message "$Name completed in $($sw.ElapsedMilliseconds) ms"
        return $result
    } catch {
        Write-AgentLog -Level WARN -Message "$Name failed: $($_.Exception.Message)"
        return $Default
    }
}

function Test-AgentElevated {
    $id = [Security.Principal.WindowsIdentity]::GetCurrent()
    return ([Security.Principal.WindowsPrincipal]$id).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

function Get-AgentRegistryValue {
    param([Parameter(Mandatory)][string]$Path, [Parameter(Mandatory)][string]$Name, $Default = $null)
    try {
        $item = Get-ItemProperty -Path $Path -Name $Name -ErrorAction Stop
        return $item.$Name
    } catch {
        return $Default
    }
}

function ConvertTo-AgentHashtable {
    <# ConvertFrom-Json gives PSCustomObjects in PS 5.1; convert recursively to hashtables/arrays. #>
    param($InputObject)
    if ($null -eq $InputObject) { return $null }
    if ($InputObject -is [System.Collections.IDictionary]) { return $InputObject }
    if ($InputObject -is [System.Management.Automation.PSCustomObject]) {
        $h = @{}
        foreach ($p in $InputObject.PSObject.Properties) { $h[$p.Name] = ConvertTo-AgentHashtable $p.Value }
        return $h
    }
    if ($InputObject -is [System.Collections.IEnumerable] -and $InputObject -isnot [string]) {
        return , @($InputObject | ForEach-Object { ConvertTo-AgentHashtable $_ })
    }
    return $InputObject
}

function ConvertTo-AgentList {
    <# Like ConvertTo-AgentHashtable for a JSON array, but emits items so @(ConvertTo-AgentList $x) is a flat array. #>
    param($InputObject)
    foreach ($item in @($InputObject)) {
        if ($null -ne $item) { ConvertTo-AgentHashtable $item }
    }
}

function Get-AgentLoggedOnUser {
    try { return (Get-CimInstance -ClassName Win32_ComputerSystem -ErrorAction Stop).UserName } catch { return $null }
}

Export-ModuleMember -Function *
