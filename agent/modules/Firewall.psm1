# Windows Defender Firewall profile status (effective policy, including GPO).

Import-Module (Join-Path $PSScriptRoot 'Common.psm1')

function ConvertTo-InboundAction {
    param($Value)
    $s = [string]$Value
    # NotConfigured means the Windows default applies, which is Block for inbound
    if ($s -eq 'NotConfigured' -or $s -eq '') { return 'Block' }
    return $s
}

function Get-AgentFirewall {
    $profiles = @{}
    foreach ($p in Get-NetFirewallProfile -PolicyStore ActiveStore -ErrorAction Stop) { $profiles[[string]$p.Name] = $p }
    $enabled = { param($p) $p -and ([string]$p.Enabled -eq 'True') }
    return @{
        domain_profile_enabled  = [bool](& $enabled $profiles['Domain'])
        private_profile_enabled = [bool](& $enabled $profiles['Private'])
        public_profile_enabled  = [bool](& $enabled $profiles['Public'])
        domain_inbound_action   = ConvertTo-InboundAction $profiles['Domain'].DefaultInboundAction
        private_inbound_action  = ConvertTo-InboundAction $profiles['Private'].DefaultInboundAction
        public_inbound_action   = ConvertTo-InboundAction $profiles['Public'].DefaultInboundAction
    }
}

function Enable-AgentFirewall {
    param([string[]]$Profiles = @('Domain', 'Private', 'Public'))
    Set-NetFirewallProfile -Profile $Profiles -Enabled True -ErrorAction Stop
    return "Enabled firewall profiles: $($Profiles -join ', ')"
}

Export-ModuleMember -Function Get-AgentFirewall, Enable-AgentFirewall
