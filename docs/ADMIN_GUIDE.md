# Admin guide

## First steps after deployment

1. Sign in as `admin`, change the password, and enable MFA (profile menu).
2. Create named accounts for your team under **Users** and stop using the shared admin.
3. Check the compliance weights and thresholds under **Settings**.
4. Install the agent on a pilot group (see [AGENT_GUIDE.md](AGENT_GUIDE.md)) and put those machines in the
   **Pilot Ring** group.
5. Create policies in `monitor` mode, review the results, then widen the assignment.
6. Optionally connect Active Directory (see [below](#active-directory-computers)) to find machines without an agent.

## Roles

| Role | Can |
|---|---|
| Super Administrator | Everything, including users, roles, settings and integrations |
| IT Administrator | Manage endpoints, policies, updates, patches, AV, firewall, USB, software, groups, alerts, reports |
| Security Administrator | Manage policies, AV, firewall, USB, alerts, security; read endpoints; read the audit log |
| Auditor | Read endpoints, policies, compliance and the audit log; run reports |
| Read-only User | Read endpoints, policies and compliance |

Accounts lock after repeated failed sign-ins (**Settings**: `max_failed_logins`, `lockout_duration_minutes`).

## Compliance score

Each endpoint gets a 0–100 score per category. The overall score is the weighted average of the categories that have
data. A category with nothing reported (for example no patch data yet) is left out instead of counted as zero.

| Category | Default weight | Scored on |
|---|---|---|
| Antivirus | 20 | Installed, real-time on, service running, definitions ≤ 3 days, scan ≤ 7 days (when the product reports scans) |
| Windows Update | 20 | Share of applicable updates installed; failures and long-pending updates count against it |
| Security patches | 20 | Missing patches weighted by severity |
| USB | 15 | Unauthorised storage devices connected |
| Firewall | 10 | Domain, private and public profiles enabled; public inbound blocked |
| BitLocker | 10 | System drive fully encrypted and protection on |
| Account security | 5 | Local admins within limit, LAPS, screen lock, TPM, Secure Boot |

If a deployed policy for a category reports non-compliant, that category's score is capped at the policy result.
Endpoints below the threshold (default 80) raise an alert.

## Policies

A policy has a **category**, **settings**, an **enforcement mode** and **assignments**.

| Mode | Behaviour |
|---|---|
| `monitor` | Evaluate and report |
| `audit` | Same as monitor, flagged for review |
| `enforce` | Evaluate and remediate, but only on agents installed with `-EnableEnforcement` |

Deployment status moves through `draft` → `testing` → `pilot` → `deployed` → `retired`. A `deployed` policy
reaches every assigned target. A `testing` or `pilot` policy reaches only endpoints in pilot-type groups or endpoints
assigned individually, so a broad assignment can be piloted safely. Assign policies to all endpoints, a group, a
department or one endpoint.

Settings the agent understands (defaults in brackets):

| Category | Settings |
|---|---|
| `usb` | `storage_access` (`block` \| `read_only` \| `allow`) [block]; the USB allowlist is honoured |
| `antivirus` | `require_realtime` [true], `max_definition_age_days` [3], `max_scan_age_days` [7], `required_product` [any]; set this to your real product, e.g. `CrowdStrike` |
| `firewall` | `domain_enabled`, `private_enabled`, `public_enabled` [true], `public_inbound_action` [Block] |
| `bitlocker` | `require_encryption` [true], `require_tpm` [false] |
| `screen_lock` | `max_timeout_seconds` [900] |
| `account_security` | `max_local_admins` [2], `require_laps` [false], `disable_guest` [false] |
| `windows_update` | `max_pending_days` [14], `auto_install`, `allow_reboot` |
| `security_patch` | `max_critical_age_days` [7], `max_high_age_days` [14], `max_medium_age_days` [30] |
| `software` | Uses the software blocklist (**Software** → Lists) |
| `custom` | `script`, `expected_output`; runs only on agents installed with `-AllowCustomScripts` |

**Exceptions**: approve a time-limited exception for one endpoint and one policy (for example a lab machine that needs
USB storage). It expires automatically.

## Remote actions

From an endpoint's page or with a bulk selection in the AV, firewall, security or update views: scan or install
updates, AV scan, update definitions, enable firewall, resume BitLocker, reboot. Commands are queued and picked up at
the next check-in (≤ 5 minutes). Changes only happen on agents with enforcement enabled; others report the command as
failed with "Remote actions are disabled on this endpoint".

**Maintenance windows** (Updates → Maintenance windows) apply to all endpoints or to one group. When you queue an
update installation with *respect maintenance window* checked, an agent outside its windows declines it. Endpoints
with no applicable window install at any time.

## Alerts

Raised for:
- real-time protection off, threats detected, or outdated definitions
- firewall off
- BitLocker off or suspended
- too many local admins
- blocked software
- unauthorised USB devices
- policy violations
- scores below threshold
- endpoints that stop checking in (after `offline_threshold_minutes`, default 30)

Assign alerts, add notes, acknowledge and resolve them. Unacknowledged alerts escalate on a schedule. Alerts for telemetry
conditions (AV off, firewall off, offline, and so on) resolve themselves when the condition clears. USB breaches stay
open for review.

## Active Directory computers

Connecting AD shows which machines in the domain have no agent. The sync only reads from AD; it never changes it.

**Set up with Windows sign-in** (recommended when the server is domain-joined Windows, and the only encrypted option
when the domain controllers have no LDAPS certificate)
1. Under **Integrations**, add an *Active Directory* integration and turn on **Windows Auth**.
2. Enter the **Base DN** (`DC=corp,DC=example,DC=com` or one OU). Leave **Host** empty to let Windows pick a domain
   controller, or name one.
3. Press **Test**, then **Sync now**.

The server signs in as the Windows account it runs under, using Kerberos with signing and sealing, so the traffic is
encrypted and no password is stored. That account is:
- the computer account (`DOMAIN\SERVER$`) for the Windows server install, which runs as SYSTEM;
- your own account when the tool runs on your machine with `run-local.ps1` or `install-local.ps1`.

Both can read computer accounts without extra rights. This mode needs a domain-joined Windows host; it doesn't work in
Docker.

**Set up with a service account** (LDAPS or StartTLS)
1. Create a service account in AD. A normal domain user can read computer accounts, so it needs no extra rights. Set
   its password not to expire, or plan to rotate it.
2. Under **Integrations**, add an *Active Directory* integration with these settings:
   - **Host:** a domain controller or the domain name.
   - **Base DN:** the whole domain (`DC=corp,DC=example,DC=com`) or one OU.
   - **Bind user and password:** the account from step 1, as `name@domain` or a full DN.
3. Choose how to encrypt the connection:
   - **LDAPS** (`use_ssl`, port 636) is the default.
   - **StartTLS** works on port 389.
   - Plain LDAP is refused unless you turn on `allow_plaintext`, because it would send the password unencrypted.
   - The domain controller's certificate is checked against the server's trusted roots. Your enterprise CA is already
     trusted on a domain-joined server.
4. Press **Test**, which signs in and reads the base DN, then **Sync now**.

**Sync behaviour**
- **Schedule:** enabled integrations sync every `sync_interval_hours`, 6 by default.
- **Failures:** after a failed sync, the next attempt waits a full interval, so a wrong password can't lock the
  account.
- **Narrowing:** `computer_filter` adds an LDAP condition, for example `(operatingSystem=Windows*)`.

**AD Computers** (under Overview) matches each account to an agent by computer name and puts it in one of these groups:

| Group | Meaning |
|---|---|
| Agent installed | An agent with this name is reporting |
| No agent | Enabled, signed in to the domain in the last 90 days, no agent: install one |
| Stale | Enabled, but no domain sign-in for 90 days or ever: probably retired, a cleanup candidate in AD |
| Disabled in AD | The account is disabled |

The sign-in date is AD's `lastLogonTimestamp`, which can lag by up to 14 days.

The **Agents not in AD** tab lists agents with no matching computer account in the synced part of AD. These are
usually workgroup machines, other domains, or computers outside the base DN.

Synced computers are kept separate from **Endpoints**: a machine without an agent has no compliance data, and counting
it would lower fleet scores. Computers that leave AD (or the base DN) are removed from the list at the next sync.

## Reports

**Reports** exports compliance, inventory, update, patch, AV, USB and audit data as Excel or PDF. Scheduled reports
run daily, weekly or monthly.

## Housekeeping

A nightly job (03:00 UTC) deletes compliance history older than `data_retention_days`, and audit log entries older
than twice that. Decommission
retired machines instead of deleting them: this keeps their history and revokes their agent token.
