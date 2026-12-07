# Agent guide

The agent is a set of Windows PowerShell 5.1 scripts. Installed, it runs as a SYSTEM scheduled task at startup and
checks in every 5 minutes. It needs no extra runtime and no inbound ports.

Supported: Windows 10 and 11, and Windows Server 2016 and later.

## Install

From an **elevated** PowerShell on the endpoint, in the `agent` folder:

```powershell
.\install.ps1 -ServerUrl https://compliance.corp.example.com -RegistrationSecret '<AGENT_SECRET>'
```

| Parameter | Default | Purpose |
|---|---|---|
| `-ServerUrl` | required | Server base URL, without `/api` |
| `-RegistrationSecret` | required | The server's `AGENT_SECRET`; stored DPAPI-encrypted (machine scope). Can come from the `ITC_REGISTRATION_SECRET` environment variable instead |
| `-EnableEnforcement` | off | Allow remediation of `enforce` policies and change-making remote actions |
| `-AllowCustomScripts` | off | Allow `custom` policies to run their PowerShell check script |
| `-Proxy` | `system` | `system`, `none`, or a proxy URL |
| `-AssetTag` | empty | Sent at registration |
| `-InstallDir` / `-DataDir` | Program Files / ProgramData | |

The installer copies the agent to `C:\Program Files\ITComplianceAgent`, writes config to
`C:\ProgramData\ITComplianceAgent` (ACL limited to SYSTEM and Administrators), registers the
**IT Compliance Agent** scheduled task, and starts it. The endpoint appears in the console within a minute.

Remove the agent with `.\uninstall.ps1` (add `-KeepData` to keep config and logs). Settings the agent enforced, such as a
USB block, stay in place. Decommission the endpoint in the console to revoke its token.

## Deploying with Group Policy

`deploy\gpo` installs the agent on every computer in an OU at its next boot. It always installs report-only.

1. **Server first.** Endpoints need a server they can reach over HTTPS, with a certificate they trust (see
   [DEPLOYMENT.md](DEPLOYMENT.md)). A server on someone's laptop, bound to `127.0.0.1`, is not reachable.
2. **Create the share** on a file server, from an elevated PowerShell in the repository:

   ```powershell
   .\deploy\gpo\New-AgentShare.ps1 -Path D:\Shares\ITComplianceAgent `
       -ServerUrl https://compliance.corp.example.com -RegistrationSecret '<AGENT_SECRET>'
   ```

   This copies the agent and writes `deploy.json`, which holds the server URL and the secret. It then shares the folder
   as `ITComplianceAgent$`, readable only by *Domain Computers*. The secret is kept out of SYSVOL because every domain
   user can read SYSVOL.
3. **Create a GPO** and link it to a pilot OU. Under *Computer Configuration > Policies > Windows Settings > Scripts >
   Startup > PowerShell Scripts*, add:
   - **Script:** `\\<server>\ITComplianceAgent$\Deploy-Agent.ps1`
   - **Parameters:** `-SharePath \\<server>\ITComplianceAgent$`

   The script prints the exact values.
4. **Reboot one pilot machine**, or run `gpupdate /force` and reboot it. Check
   `C:\ProgramData\ITComplianceAgent\deploy.log`, and look for the machine under **AD Computers** → *Agent installed*
   after the next sync.

At each boot `Deploy-Agent.ps1` does one of the following:
- **Already installed, same version as the share:** does nothing, and starts the task if it isn't running.
- **Missing or older:** installs from a local copy of the share.
- **Server:** skipped, unless you add `-AllowServer` to the script parameters (domain controllers also need
  `-AllowDomainController`).
- **Older than Windows 10 / Server 2016:** skipped and logged.

It never passes `-EnableEnforcement` or `-AllowCustomScripts`. To upgrade the agent, rerun `New-AgentShare.ps1`;
endpoints pick up the new version at their next boot. Removing the GPO does not uninstall the agent.

## Monitor-only vs enforcement

By default the agent **only reads and reports**. Two conditions must both hold before it changes anything:

1. The policy's enforcement mode is `enforce` (set in the console), **and**
2. The agent was installed with `-EnableEnforcement` (`EnforcementEnabled: true` in config).

Otherwise a violation is reported with status *pending* and the note "not remediated: enforcement disabled in agent
config". This lets you pilot policies on real machines without risk.

Remote actions follow the same rule:

| Always allowed | Need enforcement enabled |
|---|---|
| refresh policies, collect inventory, run compliance check, scan updates | install updates/patches, AV scan, update AV definitions, enable firewall, resume BitLocker, reboot, restart agent |

`bitlocker_enable` always refuses: turning on BitLocker must escrow a recovery key first, so use Intune or Group Policy.
Reboots give the user a 5-minute warning.

## What it collects

| Area | Source |
|---|---|
| Hardware, OS, network, logged-on user | CIM (`Win32_ComputerSystem`, `Win32_OperatingSystem`, `Win32_BIOS`, adapters) |
| Antivirus | Windows Security Center (`SecurityCenter2`), detailed Defender status where Defender is active; third-party products such as CrowdStrike are recognised |
| Firewall | `Get-NetFirewallProfile` |
| BitLocker, TPM, Secure Boot | `Get-BitLockerVolume`, `Get-Tpm`, `Confirm-SecureBootUEFI` / registry |
| Accounts | Local Administrators membership, LAPS (legacy and Windows LAPS), screen-saver lock |
| Updates and patches | Windows Update Agent API (respects WSUS/WUfB), cached for 6 hours |
| Software | Uninstall registry keys (machine and per-user), cached for 24 hours |
| USB | Connected USBSTOR/UASP storage devices; new devices are reported as events |

It does not collect file contents, browsing data or keystrokes.

## Configuration file

`C:\ProgramData\ITComplianceAgent\agent.json`:

| Key | Default | |
|---|---|---|
| `CheckinIntervalSeconds` | 300 | The server can override this |
| `UpdateScanHours` | 6 | How often to re-run the (slow) Windows Update scan |
| `SoftwareInventoryHours` | 24 | |
| `RequestTimeoutSeconds` | 60 | |
| `LogLevel` | `INFO` | `DEBUG` for troubleshooting |

After editing, restart the agent: `Restart-ScheduledTask` is unavailable, so run
`Stop-ScheduledTask 'IT Compliance Agent'; Start-ScheduledTask 'IT Compliance Agent'`.

## Trying it without installing

Run it once in your own session. No admin rights are needed, though TPM status and some BitLocker detail then show
as *unknown*:

```powershell
cd agent
copy config\agent.json config\agent.local.json      # set ServerUrl and RegistrationSecret
powershell -ExecutionPolicy Bypass -File .\ComplianceAgent.ps1 -ConfigPath .\config\agent.local.json -RunOnce -Console
```

Add `-FullScan` to ignore the update and software caches. A non-elevated run keeps its state under
`%LOCALAPPDATA%\ITComplianceAgent`.

## Troubleshooting

| Symptom | Check |
|---|---|
| Endpoint never appears | `C:\ProgramData\ITComplianceAgent\logs\agent.log`; `Test-NetConnection <server> -Port 443`; the registration secret |
| "Could not establish trust relationship" | The endpoint does not trust the server certificate (see DEPLOYMENT.md, step 2) |
| 401 errors in the log | The token was revoked or `SECRET_KEY` rotated; the agent re-registers automatically |
| Endpoint shows offline | Task state: `Get-ScheduledTask 'IT Compliance Agent' \| Get-ScheduledTaskInfo` |
| TPM shows unknown | The agent is not running elevated; install it as the SYSTEM task |
| Updates look stale | The scan is cached for `UpdateScanHours`; send *Scan updates* from the console |
