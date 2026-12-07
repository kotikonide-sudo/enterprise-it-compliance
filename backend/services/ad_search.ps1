# Read-only AD computer search through Windows' LDAP client, as the identity running the server.
# Kerberos/Negotiate with signing and sealing, so the traffic is encrypted without LDAPS.
# Works on PowerShell 3.0+ (Server 2012). Input comes from environment variables, output is one JSON object per line.
#   ITC_LDAP_PATH    [server/]base DN
#   ITC_LDAP_FILTER  LDAP filter
#   ITC_LDAP_MODE    'check' (bind and read the base DN) or 'search'
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false
$attrs = 'distinguishedName', 'sAMAccountName', 'cn', 'dNSHostName', 'objectGUID', 'operatingSystem',
         'operatingSystemVersion', 'userAccountControl', 'lastLogonTimestamp', 'whenCreated', 'description'
try {
    $root = New-Object System.DirectoryServices.DirectoryEntry ('LDAP://' + $env:ITC_LDAP_PATH)
    $root.psbase.AuthenticationType = [System.DirectoryServices.AuthenticationTypes]'Secure, Signing, Sealing'
    $root.psbase.RefreshCache([string[]]@('distinguishedName'))  # binds now, so errors surface here
    if ($env:ITC_LDAP_MODE -eq 'check') {
        ConvertTo-Json -Compress @{
            server = $root.psbase.Options.GetCurrentServerName()
            identity = [Security.Principal.WindowsIdentity]::GetCurrent().Name
            dn = [string]$root.psbase.Properties['distinguishedName'].Value
        }
        exit 0
    }
    $searcher = New-Object System.DirectoryServices.DirectorySearcher $root, $env:ITC_LDAP_FILTER, ([string[]]$attrs)
    $searcher.PageSize = 500
    $searcher.SearchScope = 'Subtree'
    $results = $searcher.FindAll()
    try {
        foreach ($r in $results) {
            $o = @{}
            foreach ($a in $attrs) {
                $v = $r.Properties[$a.ToLower()]
                if (-not $v -or $v.Count -eq 0) { continue }
                $x = $v[0]
                if ($x -is [byte[]]) { $x = 'base64:' + [Convert]::ToBase64String($x) }
                elseif ($x -is [datetime]) { $x = $x.ToString('yyyyMMddHHmmss') + '.0Z' }  # already UTC
                $o[$a] = [string]$x
            }
            ConvertTo-Json -Compress $o
        }
    } finally { $results.Dispose() }
} catch {
    $e = $_.Exception
    while ($e.InnerException) { $e = $e.InnerException }
    [Console]::Error.WriteLine($e.Message.Trim())
    exit 1
}
