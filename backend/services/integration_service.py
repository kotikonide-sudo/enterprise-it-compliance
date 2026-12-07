import smtplib
import socket
from datetime import datetime
from fastapi import HTTPException, status
import httpx
from sqlalchemy.orm import Session
from models.integration import Integration
from models.user import User
from schemas.integration import IntegrationCreate, IntegrationUpdate
from models.directory import DirectoryComputer
from services import audit_service, directory_service
from utils.encryption import decrypt_config, encrypt_config, mask_config

# Required config keys per integration type (validated on save)
REQUIRED_KEYS = {
    "active_directory": ["host", "base_dn", "bind_user", "bind_password"],
    "wsus": ["server_url"],
    "defender": ["tenant_id", "client_id", "client_secret"],
    "intune": ["tenant_id", "client_id", "client_secret"],
    "email": ["smtp_host", "smtp_port", "from_address"],
    "syslog": ["host", "port"],
    "custom": ["url"],
}
# Active Directory with windows_auth: no stored credentials, and the host is optional (Windows finds a DC)
WINDOWS_AUTH_KEYS = ["base_dn"]


def integration_out(i: Integration) -> dict:
    return {"id": i.id, "name": i.name, "integration_type": i.integration_type, "config": mask_config(i.config),
            "is_enabled": i.is_enabled, "status": i.status, "last_sync": i.last_sync,
            "error_message": i.error_message, "created_at": i.created_at, "updated_at": i.updated_at}


def get(db: Session, integration_id: int) -> Integration:
    i = db.get(Integration, integration_id)
    if not i:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Integration not found")
    return i


def _validate(integration_type: str, config: dict, enabling: bool) -> None:
    if not enabling:
        return
    required = REQUIRED_KEYS.get(integration_type, [])
    if integration_type == "active_directory" and config.get("windows_auth"):
        required = WINDOWS_AUTH_KEYS  # signs in as the server's own Windows identity
    missing = [k for k in required if not config.get(k)]
    if missing:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"Missing configuration: {', '.join(missing)}")


def create(db: Session, data: IntegrationCreate, user: User) -> Integration:
    if db.query(Integration).filter(Integration.name == data.name).first():
        raise HTTPException(status.HTTP_409_CONFLICT, "Integration name already exists")
    _validate(data.integration_type, data.config, data.is_enabled)
    i = Integration(name=data.name, integration_type=data.integration_type, config=encrypt_config(data.config),
                    is_enabled=data.is_enabled, status="disconnected" if data.config else "not_configured")
    db.add(i)
    db.flush()
    audit_service.log_action(db, "integration.create", user, "integration", i.id,
                             new_value={"name": i.name, "type": i.integration_type, "config": mask_config(i.config)})
    db.refresh(i)
    return i


def update(db: Session, i: Integration, data: IntegrationUpdate, user: User) -> Integration:
    before = {"name": i.name, "is_enabled": i.is_enabled, "config": mask_config(i.config)}
    if data.name is not None:
        i.name = data.name
    if data.config is not None:
        i.config = encrypt_config(data.config, existing=i.config or {})
        i.status = "disconnected"
    if data.is_enabled is not None:
        i.is_enabled = data.is_enabled
    _validate(i.integration_type, decrypt_config(i.config), i.is_enabled)
    audit_service.log_action(db, "integration.update", user, "integration", i.id, before,
                             {"name": i.name, "is_enabled": i.is_enabled, "config": mask_config(i.config)})
    db.refresh(i)
    return i


def delete(db: Session, i: Integration, user: User) -> None:
    name = i.name
    # SQLite doesn't enforce the cascade
    db.query(DirectoryComputer).filter(DirectoryComputer.integration_id == i.id).delete(synchronize_session=False)
    db.delete(i)
    audit_service.log_action(db, "integration.delete", user, "integration", i.id, previous_value={"name": name})


def _tcp_check(host: str, port: int, timeout: float = 5.0) -> None:
    with socket.create_connection((host, port), timeout=timeout):
        pass


def _azure_token(cfg: dict, scope: str) -> None:
    resp = httpx.post(f"https://login.microsoftonline.com/{cfg['tenant_id']}/oauth2/v2.0/token",
                      data={"client_id": cfg["client_id"], "client_secret": cfg["client_secret"],
                            "grant_type": "client_credentials", "scope": scope}, timeout=10)
    if resp.status_code != 200:
        raise RuntimeError(resp.json().get("error_description", resp.text)[:300])


def test_connection(db: Session, i: Integration, user: User) -> dict:
    """Connectivity / credential check. Doesn't sync data."""
    cfg = decrypt_config(i.config)
    try:
        _validate(i.integration_type, cfg, True)
        t = i.integration_type
        if t == "active_directory":
            msg = directory_service.check(cfg)
        elif t == "wsus":
            r = httpx.get(cfg["server_url"], timeout=10, verify=cfg.get("verify_ssl", True))
            msg = f"WSUS responded HTTP {r.status_code}"
        elif t == "defender":
            _azure_token(cfg, "https://api.securitycenter.microsoft.com/.default")
            msg = "Obtained Microsoft Defender API token"
        elif t == "intune":
            _azure_token(cfg, "https://graph.microsoft.com/.default")
            msg = "Obtained Microsoft Graph token"
        elif t == "email":
            smtp_cls = smtplib.SMTP_SSL if cfg.get("use_ssl") else smtplib.SMTP
            with smtp_cls(cfg["smtp_host"], int(cfg["smtp_port"]), timeout=10) as s:
                if cfg.get("use_tls", True) and not cfg.get("use_ssl"):
                    s.starttls()
                if cfg.get("smtp_username"):
                    s.login(cfg["smtp_username"], cfg.get("smtp_password", ""))
            msg = "SMTP connection and authentication succeeded"
        elif t == "syslog":
            if cfg.get("protocol", "udp").lower() == "tcp":
                _tcp_check(cfg["host"], int(cfg["port"]))
            else:
                with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                    s.sendto(b"<14>it-compliance: connection test", (cfg["host"], int(cfg["port"])))
            msg = "Syslog test message sent"
        else:
            r = httpx.get(cfg["url"], timeout=10, headers=cfg.get("headers") or {})
            msg = f"Endpoint responded HTTP {r.status_code}"
        i.status, i.error_message = "connected", None
        if t != "active_directory":  # for AD, last_sync means the last successful computer sync
            i.last_sync = datetime.utcnow()
        ok = True
    except HTTPException as e:
        i.status, i.error_message, ok, msg = "not_configured", str(e.detail), False, str(e.detail)
    except Exception as e:  # network/auth errors of many kinds
        i.status, i.error_message, ok, msg = "error", str(e)[:1000], False, str(e)[:300]
    audit_service.log_action(db, "integration.test", user, "integration", i.id,
                             result="success" if ok else "failure", details=msg)
    return {"success": ok, "status": i.status, "message": msg}
