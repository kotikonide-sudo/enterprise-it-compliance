# Deployment

There are two supported ways to run the server:

- **Windows server, no Docker** (below): one Python process serves the API and the console over HTTPS. It uses
  SQLite by default, or MySQL.
- **Docker** ([further down](#docker)): MySQL, the backend and nginx as containers.

Whichever you choose, endpoints must be able to resolve the server's name and must trust its certificate. See
[Certificates](#certificates).

## Windows server (no Docker)

**Requirements**
- Windows Server 2016+ or Windows 10/11. Server 2012 R2 works too, with the extra steps in
  [Windows Server 2012 R2](#windows-server-2012-r2).
- Python 3.11+ installed *for all users*: the service runs as SYSTEM.
- Node.js 20, or a package built elsewhere with `package-server.ps1` (then pass `-SkipFrontendBuild`).
- The repository copied to a permanent location such as `C:\ITCompliance`. Use a path SYSTEM can read; avoid a user's
  profile folder.

**Install**: from an elevated PowerShell:

```powershell
cd C:\ITCompliance\deploy\windows
# Certificate issued by your internal CA, exported with its private key:
.\install-server.ps1 -ServerName compliance.corp.example.com -PfxFile C:\certs\compliance.pfx -PfxPassword (Read-Host -AsSecureString)
# or PEM files:  -CertFile server.crt -KeyFile server.key
# or, for a pilot only:  -SelfSigned
```

The script:
1. Creates `backend\.venv` and installs dependencies, then builds the console.
2. Creates `C:\ProgramData\ITComplianceServer`, readable only by SYSTEM and Administrators. It holds:
   - `server.env`: settings, with a freshly generated `SECRET_KEY` and `AGENT_SECRET`
   - `compliance.db`: the SQLite database
   - `certs\`: the certificate and key
   - `logs\`
3. Runs the database migrations and seeds the first admin, **printing its password once**.
4. Registers the **IT Compliance Server** scheduled task (SYSTEM, at startup, restarts on failure), opens the port in
   Windows Firewall (Domain and Private profiles), starts the server and waits for it to report ready.

At the end it prints the URL and the command that shows the agent registration secret.

| Parameter | Default | |
|---|---|---|
| `-ServerName` | required | Name endpoints use; must match the certificate |
| `-Port` | 443 | |
| `-DatabaseUrl` | SQLite file in the data folder | e.g. `mysql+pymysql://user:pass@dbhost:3306/it_compliance?charset=utf8mb4` |
| `-DataDir` | `C:\ProgramData\ITComplianceServer` | |
| `-PythonExe` | `python` | Full path if Python isn't on PATH |
| `-SkipFrontendBuild` | off | Use an existing `frontend\dist` |

**Upgrading**: replace the code, then re-run `install-server.ps1` with the same `-ServerName`, omitting the certificate
arguments to keep the current certificate. Settings, secrets and data are kept, and new migrations are applied.

**Removing**: `.\uninstall-server.ps1` removes the task and the firewall rule and keeps the data. Add `-RemoveData` to
delete the database, settings and certificates too.

**SQLite or MySQL?** SQLite (in WAL mode) handles a few hundred endpoints checking in every 5 minutes. Beyond about 500
endpoints, or if you need replication or point-in-time recovery, use MySQL 8.0.13+. Create an empty `utf8mb4`
database and pass `-DatabaseUrl`.

**Backups (SQLite)**: copy the database with SQLite's online backup, which is safe while the server runs:
```powershell
C:\ITCompliance\backend\.venv\Scripts\python.exe -c "import sqlite3; s=sqlite3.connect(r'C:\ProgramData\ITComplianceServer\compliance.db'); d=sqlite3.connect(r'D:\Backups\compliance.db'); s.backup(d)"
```
Schedule it daily, and back up `server.env` too: without its `SECRET_KEY`, every agent has to re-register.

**Logs**: `C:\ProgramData\ITComplianceServer\logs\server.err.log` (Uvicorn writes its log to stderr). The previous run's
log is kept as `.1`.

**Port 80**: the server listens only on the HTTPS port. Give users the `https://` URL; the agent installer warns if
it is given plain HTTP.

### Windows Server 2012 R2

> Server 2012 and 2012 R2 are out of support: Extended Security Updates ended in October 2026, so the OS gets no
> security fixes. This server holds the agent registration secret and can send commands (updates, reboots) to every
> endpoint, so treat a 2012 host as temporary: keep the firewall rule on the Domain profile, don't use the server for
> anything else, and plan a move to 2016 or later. Moving is a re-install plus copying `C:\ProgramData\ITComplianceServer`.

Python 3.11 supports 2012 R2 but not plain Server 2012 (Windows 8.0 level); Node.js 20 supports neither. So build a
package on a workstation and install from it:

1. **On a workstation** with Node.js 20 and Python (any 3.x with pip), in the repository:
   ```powershell
   .\deploy\windows\package-server.ps1
   ```
   This writes `it-compliance-server-<date>.zip`: the backend, the built console, the agent, scripts, docs, and every
   Python dependency as wheels for 64-bit Python 3.11, so the server needs no internet access. Local settings,
   databases and `agent.local.json` are left out.
2. **On the server**: make sure it is fully patched (Python needs KB2919355 and the Universal C Runtime, KB2999226).
   Install **64-bit Python 3.11.9** for all users: it is the last 3.11 release with a Windows installer and still
   gets security fixes through October 2027 via source releases. Tick *Install for all users* and *Add to PATH*.
3. Extract the zip to `C:\ITCompliance` (right-click, *Extract All*), then from an elevated PowerShell:
   ```powershell
   cd C:\ITCompliance\deploy\windows
   .\install-server.ps1 -ServerName compliance.corp.example.com -PfxFile C:\certs\compliance.pfx -PfxPassword (Read-Host -AsSecureString) -SkipFrontendBuild
   ```
   With bundled wheels the installer insists on 64-bit Python 3.11 and installs offline.

To upgrade, build a new package, extract it over `C:\ITCompliance` and re-run the same command without the certificate
arguments.

Notes for 2012 R2:
- Open the console from your workstation's browser. Internet Explorer 11 on the server can't run it.
- TLS is handled by Python's own OpenSSL, not Windows, so the server still offers TLS 1.3 to agents and browsers.
- The installer works with the PowerShell 4.0 that ships with 2012 R2. `-SelfSigned` creates the certificate with
  Python because `New-SelfSignedCertificate` lacks the options needed there.

## Docker

The `docker/` directory holds a three-container stack:

| Service | Image | Role |
|---|---|---|
| `db` | mysql:8.0.40 | Data, in the `db_data` volume |
| `backend` | built from `docker/backend.Dockerfile` | FastAPI and the background scheduler; not published to the host |
| `web` | built from `docker/frontend.Dockerfile` | nginx: TLS termination, React console, `/api` reverse proxy |

On start the backend waits for MySQL, runs `alembic upgrade head`, seeds roles and settings (idempotent), creates the
admin account if it does not exist, then serves on port 8000 inside the network.

### Requirements

- A Linux host (or Windows with Docker Desktop) with Docker Engine 24+ and Compose v2
- A DNS name that every endpoint can resolve, for example `compliance.corp.example.com`
- A TLS certificate for that name that **endpoints trust** (see below)
- Inbound 443 from the endpoint network; 80 is optional (it only redirects to HTTPS)

### 1. Configure

```bash
cd docker
cp .env.example .env
```

Fill in every value in `.env`. Generate secrets with `python -c "import secrets; print(secrets.token_urlsafe(48))"`.
Keep `DB_PASSWORD` to letters and digits, because it is embedded in the database URL. The backend refuses to start in
production if `SECRET_KEY` or `AGENT_SECRET` is short or left at its placeholder.

### 2. Certificate

Put the certificate chain and private key in `docker/certs/server.crt` and `docker/certs/server.key` (see
[Certificates](#certificates)). For a pilot, a self-signed pair:
```bash
openssl req -x509 -newkey rsa:3072 -sha256 -days 365 -nodes   -keyout certs/server.key -out certs/server.crt   -subj "/CN=compliance.corp.example.com" -addext "subjectAltName=DNS:compliance.corp.example.com"
```

### 3. Start

```bash
docker compose up -d --build
docker compose ps                      # all three should become healthy
docker compose logs backend | grep -A3 "Admin username"   # generated admin password, printed once
```

### Docker operations

**Backups**: back up the database daily.
```bash
docker compose exec db sh -c 'mysqldump -u root -p"$MYSQL_ROOT_PASSWORD" --single-transaction it_compliance' | gzip > it_compliance-$(date +%F).sql.gz
```
Restore with `gunzip -c file.sql.gz | docker compose exec -T db sh -c 'mysql -u root -p"$MYSQL_ROOT_PASSWORD" it_compliance'`.

**Upgrades**: pull the new code and run `docker compose up -d --build`. Migrations run automatically on backend start.
Back up first.

**Logs**: `docker compose logs -f backend web`.

## Certificates

The agent uses Windows' certificate store to validate the server. It refuses a certificate that endpoints do not
trust, and the name must match the `-ServerUrl` the agents use. Use one of:

- **Internal enterprise CA (recommended)**: domain-joined machines already trust it through Group Policy. Request a
  web-server certificate for the server name and export it with its private key as `.pfx`.
- **Public CA**: works everywhere, but needs a publicly resolvable name.
- **Self-signed, for a pilot only**: also distribute the certificate to the endpoints' *Trusted Root Certification
  Authorities* store, e.g. with a Group Policy *Public Key Policies* entry. On Windows, `install-server.ps1 -SelfSigned`
  exports the public part to `C:\ProgramData\ITComplianceServer\server-public.cer` for this.

## After installing (both methods)

1. Open `https://<server name>`, sign in as `admin`, change the password and turn on MFA under your profile.
2. Roll out agents (see [AGENT_GUIDE.md](AGENT_GUIDE.md)). For a fleet, deploy `agent\install.ps1` with Intune,
   Configuration Manager or a Group Policy startup script, passing `-ServerUrl https://<server name>` and
   `-RegistrationSecret <AGENT_SECRET>`.

## Operations

**Health**: `GET /api/health` reports liveness; `GET /api/health/ready` also checks the database (503 if down).

**Audit**: user actions are recorded in the console under Audit.

**Scaling**: the server runs a single Uvicorn worker on purpose, because the scheduled jobs (offline detection,
escalations, scheduled reports, data purge) run in-process and extra workers would duplicate them. One worker
comfortably handles a few thousand agents checking in every 5 minutes. Beyond that, move the scheduler into its own
process before adding API workers.

**Secrets rotation**:
- Changing `SECRET_KEY` signs everyone out and invalidates every agent token; agents re-register automatically
  using `AGENT_SECRET`.
- Changing `AGENT_SECRET` affects only new registrations, but agents that later need to re-register must be
  reinstalled with the new secret.

**Behind your own reverse proxy** (IIS ARR, F5, nginx): run Uvicorn on `127.0.0.1` without TLS, with `--proxy-headers`,
and set `TRUST_PROXY_HEADERS=true` in the settings. The proxy must *overwrite* `X-Forwarded-For` with the client
address, because rate limiting and audit logs trust that header. Without a proxy, leave `TRUST_PROXY_HEADERS` off
(the default): otherwise any client can fake its IP.
