# Enterprise IT Compliance & Endpoint Management

Track and enforce security baselines across a Windows fleet: antivirus, firewall, BitLocker, Windows Update,
security patches, USB storage, installed software and local account hygiene. A PowerShell agent on each endpoint
reports to a FastAPI server; IT and security staff work in a React console.

```
Windows endpoints                         Server
┌──────────────────────┐   HTTPS    ┌─────────────────────────────────────────────┐
│ ComplianceAgent.ps1  │ ─────────► │ nginx ─► FastAPI (/api) ─► MySQL            │
│ (SYSTEM sched. task) │ ◄───────── │   └──► React console (static files)         │
└──────────────────────┘  policies, └─────────────────────────────────────────────┘
                          commands
```

## What it does

- **Active Directory sync**: pulls computer accounts (read-only) and shows which machines have no agent.
- **Inventory and posture**: hardware, OS build, AV product and definitions, firewall profiles, BitLocker/TPM/Secure Boot,
  local admins, LAPS, screen lock, pending and failed updates, missing patches, installed software, USB device events.
- **Compliance scoring**: a weighted 0–100 score per endpoint across seven categories, with 30-day trend history.
- **Policies**: per-category rules deployed to all endpoints, groups, departments or single machines, in monitor,
  audit or enforce mode, with time-boxed exceptions.
- **Remote actions**: scan or install updates, AV scan, refresh definitions, enable firewall, resume BitLocker, reboot.
- **Alerts and reports**: alerts with assignment and escalation; Excel/PDF exports and scheduled reports.
- **Access control**: JWT sign-in with optional TOTP MFA, five roles, a full audit log.

The agent is **read-only by default**. It changes endpoint settings only when a policy is in `enforce` mode
*and* the agent was installed with `-EnableEnforcement`.

## Repository layout

| Path | Contents |
|---|---|
| `backend/` | FastAPI app: `routers/`, `services/`, `models/` (SQLAlchemy), `schemas/` (Pydantic), `alembic/`, `tests/` |
| `frontend/` | React 18 + Vite + Tailwind console |
| `agent/` | PowerShell 5.1 agent, `install.ps1` / `uninstall.ps1`, config template |
| `deploy/windows/` | Install the server on Windows without Docker (`install-server.ps1`); `package-server.ps1` builds an offline package for older servers |
| `deploy/gpo/` | Roll the agent out with a Group Policy startup script (`New-AgentShare.ps1`, `Deploy-Agent.ps1`) |
| `docker/` | Compose stack (MySQL, backend, nginx + frontend) |
| `scripts/` | `seed_data.py`, `reset_password.py` (forgotten console password), `generate_test_data.py` (demo fleet), `purge_test_data.py`, `setup_db.sql` |
| `docs/` | Guides, listed below |

## Quick start (local, SQLite)

```powershell
# Backend
cd backend
python -m venv .venv; .venv\Scripts\pip install -r requirements.txt -r requirements-dev.txt
# backend\.env:  DATABASE_URL=sqlite:///./dev.db  SECRET_KEY=<random 32+ chars>  AGENT_SECRET=<random 24+ chars>  ENVIRONMENT=development
.venv\Scripts\python ..\scripts\seed_data.py          # prints the admin password once
.venv\Scripts\python -m uvicorn main:app --port 8000

# Frontend (second terminal)
cd frontend; npm ci; npm run dev                      # http://localhost:5173
```

Optional: `scripts\generate_test_data.py` adds 60 simulated endpoints for demos, and `scripts\purge_test_data.py --apply`
removes them again.

## Documentation

- [Installation](docs/INSTALLATION.md): local development setup
- [Deployment](docs/DEPLOYMENT.md): production on a Windows server (no Docker) or with Docker; TLS, backups, upgrades
- [Agent guide](docs/AGENT_GUIDE.md): installing, configuring and troubleshooting the endpoint agent
- [Admin guide](docs/ADMIN_GUIDE.md): policies, scoring, alerts, roles, day-to-day operation
- [API](docs/API.md): authentication, the agent protocol, endpoint reference

## Tests

```powershell
cd backend; .venv\Scripts\python -m pytest -q
cd frontend; npm run typecheck
```
