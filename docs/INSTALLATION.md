# Installation (development)

For production use the Docker stack in [DEPLOYMENT.md](DEPLOYMENT.md).

## Prerequisites

- Python 3.11 or 3.12
- Node.js 20
- Optional: MySQL 8.0.13+ (SQLite is fine for development)
- Windows PowerShell 5.1 on any machine that will run the agent

## Backend

```powershell
cd backend
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt -r requirements-dev.txt
```

Create `backend\.env` (it is gitignored):

```ini
DATABASE_URL=sqlite:///./dev.db
SECRET_KEY=<random, 32+ characters>
AGENT_SECRET=<random, 24+ characters>
ENVIRONMENT=development
CORS_ORIGINS=http://localhost:5173
```

Generate secrets with `python -c "import secrets; print(secrets.token_urlsafe(48))"`.

For MySQL, use `DATABASE_URL=mysql+pymysql://user:password@host:3306/it_compliance?charset=utf8mb4`,
create an empty `utf8mb4` database and run `.venv\Scripts\python -m alembic upgrade head` before seeding.
If the schema was built with `scripts\setup_db.sql` instead, run `alembic stamp head`.

Seed reference data and the first admin, then start the API:

```powershell
.venv\Scripts\python ..\scripts\seed_data.py              # add --admin-password to choose one
.venv\Scripts\python -m uvicorn main:app --port 8000 --reload
```

`--reload` needs `watchfiles`, which is in `requirements-dev.txt` only: servers install `requirements.txt`.

Interactive API docs are at http://localhost:8000/api/docs (disabled when `ENVIRONMENT=production`).

| Setting | Default | Notes |
|---|---|---|
| `DATABASE_URL` | MySQL on localhost | SQLAlchemy URL |
| `SECRET_KEY` | placeholder | JWT signing key; production refuses to start with the placeholder |
| `AGENT_SECRET` | placeholder | Shared secret agents present when registering; same production check |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | 30 | |
| `REFRESH_TOKEN_EXPIRE_DAYS` | 7 | |
| `CORS_ORIGINS` | `http://localhost:5173` | Comma-separated |
| `ENVIRONMENT` | `development` | `development` echoes SQL; `production` enables HSTS and hides API docs; `test` disables the scheduler and rate limits |
| `LOG_LEVEL` | `INFO` | |
| `FRONTEND_DIST` | empty | Path to `frontend/dist`; when set, the API process also serves the console |
| `TRUST_PROXY_HEADERS` | `false` | Take the client IP from `X-Forwarded-For`; enable only behind a proxy that overwrites it |

Settings are read from environment variables, then from `.env` in the working directory. Set `APP_ENV_FILE` to use a
different file: the Windows server install uses `C:\ProgramData\ITComplianceServer\server.env`.

## Frontend

```powershell
cd frontend
npm ci
npm run dev        # http://localhost:5173, proxies /api to :8000
npm run build      # production build in frontend\dist
```

## Demo data

```powershell
cd backend
.venv\Scripts\python ..\scripts\generate_test_data.py --endpoints 60   # simulated fleet, demo policies, 30 days of history
.venv\Scripts\python ..\scripts\purge_test_data.py                     # dry run
.venv\Scripts\python ..\scripts\purge_test_data.py --apply             # remove it, keeping real agents
```

Both scripts refuse to run with `ENVIRONMENT=production`.

## Keeping it running on your own machine

```powershell
.\deploy\windows\install-local.ps1              # starts at sign-in: console and API on http://localhost:8000
.\deploy\windows\install-local.ps1 -Uninstall   # remove the task; the database is kept
```

This uses `backend\.env` and its database, needs no admin rights, and listens on `127.0.0.1` only. Logs are in
`backend\logs`. Stop any `uvicorn --reload` dev server on port 8000 first.

## Running an agent against the dev server

See [AGENT_GUIDE.md](AGENT_GUIDE.md#trying-it-without-installing). In short: copy `agent\config\agent.json` to
`agent\config\agent.local.json`, set `ServerUrl` to `http://localhost:8000` and `RegistrationSecret` to your
`AGENT_SECRET`, then run `.\ComplianceAgent.ps1 -ConfigPath .\config\agent.local.json -RunOnce -Console`.
