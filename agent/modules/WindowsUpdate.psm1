# Windows Update scanning and installation through the Windows Update Agent COM API.
# Works against Windows Update, WSUS or WUfB, whichever the endpoint is configured to use.

Import-Module (Join-Path $PSScriptRoot 'Common.psm1')

$script:RebootKey = 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\WindowsUpdate\Auto Update\RebootRequired'

function Get-UpdateClassification {
    param($Categories, [string]$Title)
    $names = @($Categories | ForEach-Object { [string]$_.Name })
    if ($names -contains 'Security Updates') { return 'security' }
    if ($names -contains 'Critical Updates') { return 'critical' }
    if ($names -contains 'Definition Updates' -or $Title -match 'Security Intelligence Update|Definition Update') { return 'definition' }
    if ($names -contains 'Drivers' -or $Title -match ' - \d+\.\d+\.\d+') { return 'driver' }
    if ($names -contains 'Feature Packs' -or $names -contains 'Upgrades') { return 'feature' }
    if ($Title -match 'Cumulative Update for Windows|Security Update') { return 'security' }
    return 'other'
}

function Get-UpdateSeverity {
    param([string]$Msrc)
    switch ($Msrc) { 'Critical' { 'critical' } 'Important' { 'important' } 'Moderate' { 'moderate' } 'Low' { 'low' } default { 'unspecified' } }
}

function Get-KbFromTitle {
    param([string]$Title)
    if ($Title -match '\b(KB\d{6,8})\b') { return $Matches[1] }
    return $null
}

function Invoke-AgentUpdateScan {
    <#
      Returns the update list in server format plus internal fields (release_date, cve_ids, msrc)
      used for patch mapping and policy evaluation. Can take several minutes.
    #>
    param([int]$HistoryCount = 100)
    $session = New-Object -ComObject Microsoft.Update.Session
    $session.ClientApplicationID = 'ITComplianceAgent'
    $searcher = $session.CreateUpdateSearcher()
    $results = @{}

    $pending = $searcher.Search("IsInstalled=0 and IsHidden=0 and Type='Software'")
    foreach ($u in $pending.Updates) {
        $kb = if ($u.KBArticleIDs.Count -gt 0) { "KB$($u.KBArticleIDs.Item(0))" } else { Get-KbFromTitle $u.Title }
        $id = [string]$u.Identity.UpdateID
        $results[$id] = @{
            update_id      = $id
            title          = ([string]$u.Title).Substring(0, [Math]::Min(500, ([string]$u.Title).Length))
            description    = $u.Description
            kb_article     = $kb
            classification = Get-UpdateClassification $u.Categories $u.Title
            severity       = Get-UpdateSeverity $u.MsrcSeverity
            status         = 'pending'
            install_date   = $null
            failure_reason = $null
            release_date   = ConvertTo-AgentDate $u.LastDeploymentChangeTime
            cve_ids        = @($u.CveIDs | ForEach-Object { [string]$_ })
        }
    }

    $bootTime = (Get-CimInstance -ClassName Win32_OperatingSystem).LastBootUpTime
    $rebootPending = Test-Path $script:RebootKey
    $total = $searcher.GetTotalHistoryCount()
    $historyCutoff = (Get-Date).AddDays(-30)
    $definitionSeen = $false
    if ($total -gt 0) {
        # History is newest first, so the first entry seen for an update is its latest outcome
        foreach ($h in $searcher.QueryHistory(0, [Math]::Min($total, $HistoryCount))) {
            if ($h.Operation -ne 1) { continue }  # 1 = installation
            # Microsoft Store app updates (e.g. "9NMPJ99VJBWV-Microsoft.YourPhone") aren't OS patching
            if ([string]$h.Title -match '^[0-9A-Z]{12}-') { continue }
            $id = [string]$h.UpdateIdentity.UpdateID
            $failed = ([int]$h.ResultCode -in 4, 5)
            if ($results.ContainsKey($id)) {
                # Still pending, and the most recent install attempt failed
                if ($results[$id].status -eq 'pending' -and -not $results[$id].seen_history -and $failed) {
                    $results[$id].status = 'failed'
                    $results[$id].failure_reason = '0x{0:X8}' -f $h.HResult
                }
                $results[$id].seen_history = $true
                continue
            }
            if (-not $failed -and [int]$h.ResultCode -notin 2, 3) { continue }  # in progress / aborted
            # Old failures are history, not current state; definition updates supersede each other, keep the newest
            if ($failed -and $h.Date -lt $historyCutoff) { continue }
            if ((Get-UpdateClassification $null $h.Title) -eq 'definition') {
                if ($definitionSeen) { continue }
                $definitionSeen = $true
            }
            $status = if ($failed) { 'failed' } else { 'installed' }
            if ($status -eq 'installed' -and $rebootPending -and $h.Date -gt $bootTime) { $status = 'awaiting_reboot' }
            $categories = $null
            try { $categories = $h.Categories } catch { }
            $results[$id] = @{
                update_id      = $id
                title          = ([string]$h.Title).Substring(0, [Math]::Min(500, ([string]$h.Title).Length))
                description    = $null
                kb_article     = Get-KbFromTitle $h.Title
                classification = Get-UpdateClassification $categories $h.Title
                severity       = 'unspecified'
                status         = $status
                install_date   = if (-not $failed) { ConvertTo-AgentDate $h.Date } else { $null }
                failure_reason = if ($failed) { '0x{0:X8}' -f $h.HResult } else { $null }
                release_date   = $null
                cve_ids        = @()
                seen_history   = $true
            }
        }
    }
    # A failed attempt for a KB that later installed (different revision / UpdateID) is resolved
    $installedKbs = @{}
    foreach ($r in $results.Values) { if ($r.kb_article -and $r.status -in 'installed', 'awaiting_reboot') { $installedKbs[$r.kb_article] = $true } }
    return @($results.Values | Where-Object { -not ($_.status -eq 'failed' -and -not $_.release_date -and $_.kb_article -and $installedKbs.ContainsKey($_.kb_article)) })
}

function ConvertTo-AgentUpdatePayload {
    <# Strip internal fields before sending. #>
    param($Updates)
    foreach ($u in @($Updates)) {
        @{
            update_id = $u.update_id; title = $u.title; description = $u.description; kb_article = $u.kb_article
            classification = $u.classification; severity = $u.severity; status = $u.status
            install_date = $u.install_date; failure_reason = $u.failure_reason
        }
    }
}

function Test-InMaintenanceWindow {
    <# Windows come from the server (day_of_week 0 = Monday, null = every day; times in endpoint local time). #>
    param($Windows, [switch]$RequireReboot)
    $list = @($Windows | Where-Object { $_ })
    if ($list.Count -eq 0) { return $true }
    $now = Get-Date
    $dow = ([int]$now.DayOfWeek + 6) % 7
    $minute = $now.Hour * 60 + $now.Minute
    foreach ($w in $list) {
        if ($RequireReboot -and -not $w.allow_reboot) { continue }
        if ($null -ne $w.day_of_week -and [int]$w.day_of_week -ne $dow) { continue }
        $s = [datetime]::ParseExact($w.start_time, 'HH:mm', $null); $e = [datetime]::ParseExact($w.end_time, 'HH:mm', $null)
        $start = $s.Hour * 60 + $s.Minute; $end = $e.Hour * 60 + $e.Minute
        $inside = if ($start -le $end) { $minute -ge $start -and $minute -lt $end } else { $minute -ge $start -or $minute -lt $end }
        if ($inside) { return $true }
    }
    return $false
}

function Install-AgentUpdates {
    <# Installs matching pending updates. Matches by UpdateID or KB. Requires elevation. #>
    param([string[]]$UpdateIds = @(), [string[]]$KbArticles = @(), [switch]$AllowReboot)
    $session = New-Object -ComObject Microsoft.Update.Session
    $session.ClientApplicationID = 'ITComplianceAgent'
    $pending = $session.CreateUpdateSearcher().Search("IsInstalled=0 and IsHidden=0 and Type='Software'").Updates
    $toInstall = New-Object -ComObject Microsoft.Update.UpdateColl
    foreach ($u in $pending) {
        $kbs = @($u.KBArticleIDs | ForEach-Object { "KB$_" })
        $wanted = ($UpdateIds -contains [string]$u.Identity.UpdateID) -or
            (@($kbs | Where-Object { $KbArticles -contains $_ -or $UpdateIds -contains $_ }).Count -gt 0)
        if ($wanted) {
            if (-not $u.EulaAccepted) { $u.AcceptEula() }
            [void]$toInstall.Add($u)
        }
    }
    if ($toInstall.Count -eq 0) { return 'Nothing to install: requested updates are not pending on this endpoint' }

    $downloader = $session.CreateUpdateDownloader(); $downloader.Updates = $toInstall
    [void]$downloader.Download()
    $installer = $session.CreateUpdateInstaller(); $installer.Updates = $toInstall
    $result = $installer.Install()
    $msg = "Installed $($toInstall.Count) update(s), result code $($result.ResultCode)"
    if ($result.RebootRequired) {
        if ($AllowReboot) {
            shutdown.exe /r /t 300 /c "IT Compliance: restarting in 5 minutes to finish installing updates" | Out-Null
            $msg += '; reboot scheduled in 5 minutes'
        } else {
            $msg += '; reboot required'
        }
    }
    if ($result.ResultCode -ne 2) { throw $msg }
    return $msg
}

Export-ModuleMember -Function Invoke-AgentUpdateScan, ConvertTo-AgentUpdatePayload, Install-AgentUpdates, Test-InMaintenanceWindow
