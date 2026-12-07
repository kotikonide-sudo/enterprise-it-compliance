# API

All endpoints are under `/api`. Outside production the full OpenAPI reference is served at `/api/docs`
(`/api/openapi.json`); it is generated from the code and is the authoritative list of routes and fields.

## Authentication (console users)

```http
POST /api/auth/login            {"username": "...", "password": "...", "mfa_code": "123456"}
→ {"access_token": "...", "refresh_token": "...", "token_type": "bearer"}
```

- Send `Authorization: Bearer <access_token>` on every request. Access tokens last 30 minutes.
- Exchange the refresh token at `POST /api/auth/refresh`.
- If MFA is on and `mfa_code` is missing, login returns 401 with the header `X-MFA-Required: true`.

| Route | |
|---|---|
| `GET /api/auth/me` | Current user and permissions |
| `POST /api/auth/logout` | Revoke the refresh token |
| `POST /api/auth/change-password` | |
| `POST /api/auth/mfa/setup`, `/enable`, `/disable` | TOTP enrolment |

Permissions are checked per resource and action (`read`, `create`, `update`, `delete`). A missing permission returns 403.
Sign-in is limited to 10 requests per minute per IP, and everything else to 300.

## Resources

| Prefix | Covers |
|---|---|
| `/api/endpoints` | Fleet list (filter, sort, paginate), detail, update, decommission, queue commands, command history |
| `/api/compliance` | Dashboard summary, trend, department breakdown, per-endpoint breakdown, weights, recalculation |
| `/api/policies` | CRUD, deploy, assignments, results, exceptions |
| `/api/updates`, `/api/patches` | Inventory and status across the fleet; install actions |
| `/api/antivirus`, `/api/firewall`, `/api/security` | Posture views and bulk actions |
| `/api/usb` | Events, allowlist |
| `/api/software` | Inventory, block/allow lists |
| `/api/groups` | Endpoint groups and membership |
| `/api/alerts` | List, assign, acknowledge, resolve, notes |
| `/api/reports` | Excel/PDF exports, scheduled reports |
| `/api/audit` | Audit log |
| `/api/directory` | Computer accounts synced from Active Directory: `summary`, `computers` (filter `coverage` = `managed`, `missing_agent`, `stale` or `disabled`; `search`; `os`), `computers/export` (same filters, `format` = `csv`, `excel` or `pdf`), `agents-not-in-directory` |
| `/api/users`, `/api/settings`, `/api/integrations` | Administration. `POST /api/integrations/{id}/sync` pulls AD computers now |
| `/api/health`, `/api/health/ready` | Liveness and readiness (no auth) |

List endpoints accept `page`, `page_size`, `sort_by`, `sort_dir` (`asc` or `desc`) and resource-specific filters, and
return `{"items": [...], "total": n, "page": p, "page_size": s, "pages": n}`. Errors return `{"detail": "..."}` with a matching status code.

## Agent protocol

**Register** (once, or after the token is revoked):

```http
POST /api/agent/register
X-Agent-Secret: <AGENT_SECRET>
{"computer_name": "HYD-LT-0142", "serial_number": "PG037J1Y", "manufacturer": "...", "operating_system": "...", "asset_tag": ""}
→ {"endpoint_id": 61, "agent_id": "<uuid>", "agent_token": "<JWT, type=agent>", "checkin_interval": 300}
```

The body takes the same fields as the check-in `inventory` section.

An endpoint is identified by its serial number, so re-registering a known machine reuses its record.

**Check in** (every interval):

```http
POST /api/agent/checkin
Authorization: Bearer <agent_token>
{
  "inventory":  {...},  "antivirus": {...},  "firewall": {...},  "security": {...},
  "updates":    [...],  "patches":   [...],  "software": [...],  "usb_events": [...],
  "policy_results": [{"policy_id": "POL-USB-001", "is_compliant": false, "enforcement_status": "pending", ...}],
  "command_results": [{"id": 12, "status": "completed", "message": "..."}]
}
→ {
  "endpoint_id": 61,
  "compliance_score": 66.0,
  "checkin_interval": 300,
  "policies":  [{"policy_id": "...", "category": "usb", "enforcement_mode": "monitor", "settings": {...}}],
  "commands":  [{"id": 13, "command_type": "scan_updates", "parameters": {}}],
  "usb_allowlist": [...], "software_blocklist": [{"name": "...", "publisher": null}],
  "maintenance_windows": [{"day_of_week": 0, "start_time": "22:00", "end_time": "04:00", "allow_reboot": false}],
  "agent_update": null,
  "server_time": "2026-11-04T09:36:45"
}
```

- Sections the agent omits (for example `updates` between scans) are left unchanged on the server.
- Dates are ISO 8601 and treated as UTC.
- `command_results.status` is `completed` or `failed`.
- In `maintenance_windows`, `day_of_week` runs from 0 (Monday) to 6, or is null for every day; times are endpoint local time.
- `GET /api/agent/config` returns the check-in interval and maintenance windows without submitting data.
- A 401 means the token is no longer valid; the agent registers again.
