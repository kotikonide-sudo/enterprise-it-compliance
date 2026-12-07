# Security patch status, derived from the Windows Update scan plus installed hotfixes.

Import-Module (Join-Path $PSScriptRoot 'Common.psm1')
Import-Module (Join-Path $PSScriptRoot 'WindowsUpdate.psm1')

function ConvertTo-PatchSeverity {
    param([string]$Severity, [string]$Classification)
    switch ($Severity) {
        'critical' { return 'critical' }
        'important' { return 'high' }
        'moderate' { return 'medium' }
        'low' { return 'low' }
    }
    # Windows Update history doesn't carry MSRC severity; cumulative security updates are treated as high
    if ($Classification -eq 'security') { return 'high' }
    return 'medium'
}

function Get-AgentPatches {
    <# Security/critical updates with a KB number become patches. Installed security hotfixes fill gaps in update history. #>
    param($Updates)
    $byKb = @{}
    foreach ($u in @($Updates)) {
        if (-not $u -or -not $u.kb_article -or $u.classification -notin @('security', 'critical')) { continue }
        $status = switch ($u.status) {
            'installed' { 'installed' } 'awaiting_reboot' { 'pending' } 'failed' { 'failed' } 'downloading' { 'missing' } default { 'missing' }
        }
        $existing = $byKb[$u.kb_article]
        # One KB can map to several update entries; the least-installed state wins
        if ($existing -and $existing.status -ne 'installed') { continue }
        $byKb[$u.kb_article] = @{
            patch_id       = $u.kb_article
            title          = $u.title
            kb_article     = $u.kb_article
            severity       = ConvertTo-PatchSeverity $u.severity $u.classification
            release_date   = if ($u.release_date) { ([string]$u.release_date).Substring(0, 10) } else { $null }
            cve_ids        = @($u.cve_ids)
            status         = $status
            installed_date = if ($status -eq 'installed') { $u.install_date } else { $null }
            failure_reason = $u.failure_reason
        }
    }
    foreach ($hf in @(Get-HotFix -ErrorAction SilentlyContinue | Where-Object { $_.Description -eq 'Security Update' -and $_.HotFixID })) {
        if ($byKb.ContainsKey($hf.HotFixID)) { continue }
        $byKb[$hf.HotFixID] = @{
            patch_id = $hf.HotFixID; title = "Security Update $($hf.HotFixID)"; kb_article = $hf.HotFixID; severity = 'medium'
            release_date = $null; cve_ids = @(); status = 'installed'
            installed_date = ConvertTo-AgentDate $hf.InstalledOn; failure_reason = $null
        }
    }
    return @($byKb.Values)
}

function Install-AgentPatches {
    param([string[]]$KbArticles, [switch]$AllowReboot)
    return Install-AgentUpdates -KbArticles $KbArticles -AllowReboot:$AllowReboot
}

Export-ModuleMember -Function Get-AgentPatches, Install-AgentPatches
