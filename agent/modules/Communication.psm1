# HTTP communication with the compliance server.

Import-Module (Join-Path $PSScriptRoot 'Common.psm1')

function Initialize-AgentHttp {
    param([string]$Proxy = 'system')
    # PS 5.1 defaults to TLS 1.0/1.1 on older builds
    [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
    switch -Regex ($Proxy) {
        '^none$'   { [Net.WebRequest]::DefaultWebProxy = New-Object Net.WebProxy }
        '^system$' { [Net.WebRequest]::DefaultWebProxy = [Net.WebRequest]::GetSystemWebProxy()
                     [Net.WebRequest]::DefaultWebProxy.Credentials = [Net.CredentialCache]::DefaultNetworkCredentials }
        default    { $p = New-Object Net.WebProxy($Proxy, $true)
                     $p.Credentials = [Net.CredentialCache]::DefaultNetworkCredentials
                     [Net.WebRequest]::DefaultWebProxy = $p }
    }
}

function Invoke-AgentApi {
    <#
      Calls the server API and returns the parsed JSON response. On HTTP errors throws an exception
      whose Data['StatusCode'] holds the status code, so callers can react to 401 (re-register).
    #>
    param(
        [Parameter(Mandatory)][string]$ServerUrl,
        [Parameter(Mandatory)][ValidateSet('GET', 'POST')][string]$Method,
        [Parameter(Mandatory)][string]$Path,
        $Body,
        [string]$Token,
        [hashtable]$Headers = @{},
        [int]$TimeoutSeconds = 60,
        [int]$Retries = 3
    )
    $uri = "$ServerUrl/api$Path"
    $h = @{ 'User-Agent' = 'ITComplianceAgent/PowerShell' }
    foreach ($k in $Headers.Keys) { $h[$k] = $Headers[$k] }
    if ($Token) { $h['Authorization'] = "Bearer $Token" }

    $params = @{ Uri = $uri; Method = $Method; Headers = $h; TimeoutSec = $TimeoutSeconds; UseBasicParsing = $true }
    if ($null -ne $Body) {
        $json = ConvertTo-Json -InputObject $Body -Depth 10 -Compress
        $params.Body = [Text.Encoding]::UTF8.GetBytes($json)
        $params.ContentType = 'application/json; charset=utf-8'
    }

    for ($attempt = 1; $attempt -le $Retries; $attempt++) {
        try {
            return Invoke-RestMethod @params
        } catch [System.Net.WebException] {
            $resp = $_.Exception.Response
            $status = if ($resp) { [int]$resp.StatusCode } else { 0 }
            $detail = $_.Exception.Message
            if ($resp) {
                try {
                    $reader = New-Object IO.StreamReader($resp.GetResponseStream())
                    $text = $reader.ReadToEnd()
                    $parsed = $text | ConvertFrom-Json -ErrorAction Stop
                    if ($parsed.detail) { $detail = [string]$parsed.detail }
                    if ($parsed.errors) { $detail += ': ' + (($parsed.errors | ForEach-Object { "$($_.field) $($_.message)" }) -join '; ') }
                } catch { }
            }
            # Client errors won't succeed on retry; network errors and 5xx/429 might
            $retryable = ($status -eq 0 -or $status -ge 500 -or $status -eq 429)
            if (-not $retryable -or $attempt -eq $Retries) {
                $ex = New-Object System.Exception("$Method $Path failed (HTTP $status): $detail")
                $ex.Data['StatusCode'] = $status
                throw $ex
            }
            $delay = [math]::Min(60, [math]::Pow(2, $attempt) * 2)
            Write-AgentLog -Level WARN -Message "$Method $Path failed (HTTP $status), retrying in $delay s: $detail"
            Start-Sleep -Seconds $delay
        }
    }
}

Export-ModuleMember -Function Initialize-AgentHttp, Invoke-AgentApi
