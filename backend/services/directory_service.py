"""Active Directory computer sync over LDAP. Read-only: it searches the directory and never writes to it.

Two ways in: an ldap3 SIMPLE bind with a service account over LDAPS/StartTLS, or Windows sign-in (windows_auth),
which uses the identity running the server and Windows' own encrypted LDAP client."""
import base64
import json
import logging
import os
import re
import ssl
import subprocess
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Iterator, List, Optional
from ldap3 import NONE, SIMPLE, SUBTREE, Connection, Server, Tls
from ldap3.utils.dn import to_dn
from sqlalchemy import and_, func, or_
from sqlalchemy.orm import Session, joinedload
from models.directory import DirectoryComputer
from models.endpoint import Endpoint
from models.integration import Integration
from models.user import User
from services import audit_service
from utils.encryption import decrypt_config

logger = logging.getLogger(__name__)

ATTRIBUTES = ["sAMAccountName", "cn", "dNSHostName", "objectGUID", "operatingSystem", "operatingSystemVersion",
              "userAccountControl", "lastLogonTimestamp", "whenCreated", "description"]
UAC_ACCOUNTDISABLE = 0x2
# lastLogonTimestamp replicates lazily (up to ~14 days behind), so "stale" needs a generous window
STALE_DAYS = 90
DEFAULT_SYNC_HOURS = 6
PAGE_SIZE = 500
FILETIME_EPOCH = datetime(1601, 1, 1)
WINDOWS_SEARCH_SCRIPT = Path(__file__).with_name("ad_search.ps1")
WINDOWS_TIMEOUT = 600


# ---------------------------------------------------------------- LDAP access

def _connect(cfg: dict) -> Connection:
    """Open and bind a read-only connection. Refuses to send the password unencrypted unless allowed explicitly."""
    use_ssl = bool(cfg.get("use_ssl"))
    start_tls = bool(cfg.get("start_tls")) and not use_ssl
    if not (use_ssl or start_tls or cfg.get("allow_plaintext")):
        raise ValueError("Enable use_ssl (LDAPS, port 636) or start_tls: plain LDAP would send the bind password "
                         "unencrypted. Set allow_plaintext only for a lab.")
    # Default CA store: on Windows this is the machine's trusted roots, so an enterprise CA is trusted already
    tls = Tls(validate=ssl.CERT_REQUIRED if cfg.get("verify_ssl", True) else ssl.CERT_NONE)
    port = int(cfg.get("port") or (636 if use_ssl else 389))
    server = Server(cfg["host"], port=port, use_ssl=use_ssl, tls=tls, get_info=NONE, connect_timeout=10)
    conn = Connection(server, user=cfg["bind_user"], password=cfg["bind_password"], authentication=SIMPLE,
                      read_only=True, receive_timeout=60, raise_exceptions=False)
    return _bind(conn, start_tls)


def _bind(conn: Connection, start_tls: bool = False) -> Connection:
    if not conn.open(read_server_info=False) and conn.closed:
        raise ConnectionError(f"Cannot reach {conn.server.host}:{conn.server.port}")
    if start_tls and not conn.start_tls(read_server_info=False):
        raise ConnectionError(f"StartTLS failed: {conn.result.get('description')}")
    if not conn.bind():
        r = conn.result or {}
        detail = r.get("message") or r.get("description") or "unknown error"
        # AD puts the reason code in the message, e.g. "... data 52e" for a wrong password
        raise PermissionError(f"Bind failed: {detail}".strip())
    return conn


def _search_filter(cfg: dict) -> str:
    extra = (cfg.get("computer_filter") or "").strip()
    return f"(&(objectCategory=computer){extra})" if extra else "(objectCategory=computer)"


def _base_dns(cfg: dict) -> List[str]:
    """base_dn may list several OUs, separated by ';' or new lines."""
    bases = [b.strip() for b in re.split(r"[;\r\n]+", cfg.get("base_dn") or "") if b.strip()]
    if not bases:
        raise ValueError("No base DN configured")
    return bases


def _entries(conn: Connection, cfg: dict, base: str) -> Iterator[dict]:
    results = conn.extend.standard.paged_search(base, _search_filter(cfg), SUBTREE, attributes=ATTRIBUTES,
                                                paged_size=PAGE_SIZE, generator=True)
    for e in results:
        if e.get("type") == "searchResEntry":
            yield e
    r = conn.result or {}
    if r.get("result", 0) != 0:
        raise RuntimeError(f"Search failed: {r.get('description')} {r.get('message') or ''}".strip())


def check(cfg: dict) -> str:
    """Bind and read every base DN; used by the integration's Test button."""
    bases = _base_dns(cfg)
    if cfg.get("windows_auth"):
        infos = [_run_windows(cfg, "check", base)[0] for base in bases]
        return (f"Signed in to {infos[0].get('server')} as {infos[0].get('identity')} (Windows sign-in, encrypted) "
                f"and read {'; '.join(str(i.get('dn')) for i in infos)}")
    conn = _connect(cfg)
    try:
        for base in bases:
            if not conn.search(base, "(objectClass=*)", search_scope="BASE", attributes=["distinguishedName"]):
                r = conn.result or {}
                raise RuntimeError(f"Cannot read {base}: {r.get('description')} {r.get('message') or ''}".strip())
        return f"Signed in to {cfg['host']} as {cfg['bind_user']} and read {'; '.join(bases)}"
    finally:
        conn.unbind()


def _fetch(cfg: dict) -> List[dict]:
    """All matching computer entries, as {'dn', 'raw_attributes'}. Raises unless the whole search succeeds.
    With several base DNs, an entry found under more than one (nested OUs) is returned once."""
    bases = _base_dns(cfg)
    if cfg.get("windows_auth"):
        entries = [_windows_entry(o) for base in bases for o in _run_windows(cfg, "search", base)]
    else:
        conn = _connect(cfg)
        try:
            entries = [e for base in bases for e in _entries(conn, cfg, base)]
        finally:
            conn.unbind()
    unique = {}
    for e in entries:
        unique.setdefault((e.get("dn") or "").lower(), e)
    return list(unique.values())


# ---------------------------------------------------------------- Windows sign-in (no LDAPS needed)

def _run_windows(cfg: dict, mode: str, base: str) -> List[dict]:
    """Search through Windows' LDAP client as the identity running the server: Kerberos with signing and sealing,
    so it's encrypted even when the domain controllers have no LDAPS certificate, and no password is stored."""
    if os.name != "nt":
        raise RuntimeError("Windows sign-in needs the server to run on a domain-joined Windows host")
    host = (cfg.get("host") or "").strip()
    env = {**os.environ, "ITC_LDAP_PATH": f"{host}/{base}" if host else base,
           "ITC_LDAP_FILTER": _search_filter(cfg), "ITC_LDAP_MODE": mode}
    script = WINDOWS_SEARCH_SCRIPT.read_text(encoding="utf-8")
    # -EncodedCommand isn't subject to the execution policy, unlike -File
    powershell = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    try:
        p = subprocess.run([str(powershell), "-NoProfile", "-NonInteractive", "-EncodedCommand",
                            base64.b64encode(script.encode("utf-16-le")).decode()],
                           env=env, capture_output=True, timeout=WINDOWS_TIMEOUT,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except subprocess.TimeoutExpired:
        raise RuntimeError(f"Directory search did not finish within {WINDOWS_TIMEOUT} seconds")
    if p.returncode != 0:
        detail = p.stderr.decode("utf-8", "replace").strip().splitlines()
        raise RuntimeError(f"Directory search failed: {detail[-1] if detail else f'exit code {p.returncode}'}")
    return [json.loads(line) for line in p.stdout.decode("utf-8").splitlines() if line.strip()]


def _windows_entry(o: dict) -> dict:
    raw = {}
    for k, v in o.items():
        raw[k] = [base64.b64decode(v[7:]) if v.startswith("base64:") else v.encode("utf-8")]
    return {"dn": o.get("distinguishedName") or "", "raw_attributes": raw}


# ---------------------------------------------------------------- attribute parsing (raw values, no schema needed)

def _raw(entry: dict, attr: str) -> Optional[bytes]:
    for k, v in (entry.get("raw_attributes") or {}).items():
        if k.lower() == attr.lower() and v:
            return v[0] if isinstance(v, list) else v
    return None


def _text(entry: dict, attr: str, limit: int) -> Optional[str]:
    v = _raw(entry, attr)
    if v is None:
        return None
    s = (v.decode("utf-8", "replace") if isinstance(v, bytes) else str(v)).strip()
    return s[:limit] or None


def _int(entry: dict, attr: str) -> Optional[int]:
    s = _text(entry, attr, 30)
    try:
        return int(s) if s is not None else None
    except ValueError:
        return None


def _filetime(entry: dict, attr: str) -> Optional[datetime]:
    v = _int(entry, attr)
    if not v or v >= 0x7FFFFFFFFFFFFFFF:  # 0 and max mean "never"
        return None
    return FILETIME_EPOCH + timedelta(microseconds=v // 10)


def _generalized_time(entry: dict, attr: str) -> Optional[datetime]:
    s = _text(entry, attr, 30)
    if not s:
        return None
    try:
        return datetime.strptime(s[:14], "%Y%m%d%H%M%S")
    except ValueError:
        return None


def _guid(entry: dict) -> Optional[str]:
    v = _raw(entry, "objectGUID")
    if isinstance(v, bytes) and len(v) == 16:
        return str(uuid.UUID(bytes_le=v))
    return None


def _ou_path(dn: str) -> Optional[str]:
    """'CN=PC1,OU=Laptops,OU=HYD,DC=corp,DC=example,DC=com' -> 'HYD/Laptops'."""
    try:
        parts = to_dn(dn, decompose=True)
    except Exception:
        return None
    names = [part[1] for part in parts[1:] if part[0].upper() in ("OU", "CN")]
    return "/".join(reversed(names)) or None


def parse_entry(entry: dict) -> Optional[dict]:
    dn = entry.get("dn") or ""
    guid = _guid(entry)
    name = (_text(entry, "sAMAccountName", 101) or "").rstrip("$") or _text(entry, "cn", 100)
    if not guid or not name:
        return None
    uac = _int(entry, "userAccountControl") or 0
    return {
        "object_guid": guid, "name": name[:100], "dns_hostname": _text(entry, "dNSHostName", 255),
        "distinguished_name": dn[:500], "ou": (_ou_path(dn) or "")[:500] or None,
        "operating_system": _text(entry, "operatingSystem", 100), "os_version": _text(entry, "operatingSystemVersion", 50),
        "enabled": not uac & UAC_ACCOUNTDISABLE, "last_logon": _filetime(entry, "lastLogonTimestamp"),
        "when_created": _generalized_time(entry, "whenCreated"), "description": _text(entry, "description", 255),
    }


# ---------------------------------------------------------------- sync

def _endpoint_index(db: Session) -> dict:
    """Upper-cased computer name -> endpoint id, for endpoints that have an agent."""
    rows = (db.query(Endpoint.id, Endpoint.computer_name)
            .filter(Endpoint.agent_id.isnot(None), Endpoint.status != "decommissioned")
            .order_by(Endpoint.last_checkin.desc()).all())
    index: dict = {}
    for ep_id, name in rows:
        index.setdefault((name or "").upper(), ep_id)  # most recent check-in wins on duplicate names
    return index


def _match(index: dict, values: dict) -> Optional[int]:
    keys = [values["name"]]
    if values.get("dns_hostname"):
        keys.append(values["dns_hostname"].split(".")[0])
    for k in keys:
        if k.upper() in index:
            return index[k.upper()]
    return None


def link_endpoints(db: Session) -> int:
    """Re-match directory computers to endpoints (e.g. after new agents register). Returns the number linked."""
    index = _endpoint_index(db)
    linked = 0
    for c in db.query(DirectoryComputer):
        c.endpoint_id = _match(index, {"name": c.name, "dns_hostname": c.dns_hostname})
        linked += c.endpoint_id is not None
    return linked


def sync(db: Session, integration: Integration, user: Optional[User] = None) -> dict:
    """Mirror the directory's computer accounts. Nothing changes locally unless the whole search succeeds."""
    started = datetime.utcnow()
    cfg = decrypt_config(integration.config)
    try:
        found = {}
        skipped = 0
        for entry in _fetch(cfg):
            try:
                values = parse_entry(entry)
            except Exception:  # one odd account must not stop the sync
                logger.warning("Skipped unparseable directory entry %s", entry.get("dn"), exc_info=True)
                values = None
            if values:
                found[values["object_guid"]] = values
            else:
                skipped += 1
    except Exception as e:  # network, TLS, credentials, bad base DN or filter, PowerShell
        integration.status, integration.error_message = "error", str(e)[:1000]
        audit_service.log_action(db, "integration.sync", user, "integration", integration.id,
                                 username=None if user else "system", result="failure", details=str(e)[:300])
        db.commit()
        logger.warning("Directory sync for %s failed: %s", integration.name, e)
        return {"success": False, "message": str(e)[:300]}

    index = _endpoint_index(db)
    existing = {c.object_guid: c for c in
                db.query(DirectoryComputer).filter(DirectoryComputer.integration_id == integration.id)}
    added = linked = 0
    for guid, values in found.items():
        row = existing.pop(guid, None)
        if row is None:
            row = DirectoryComputer(integration_id=integration.id, first_seen=started)
            db.add(row)
            added += 1
        for k, v in values.items():
            setattr(row, k, v)
        row.endpoint_id = _match(index, values)
        row.last_seen = started
        linked += row.endpoint_id is not None
    for gone in existing.values():  # deleted in AD, or now outside the base DN / filter
        db.delete(gone)

    integration.status, integration.error_message, integration.last_sync = "connected", None, started
    result = {"success": True, "total": len(found), "added": added, "removed": len(existing), "linked": linked,
              "skipped": skipped}
    result["message"] = (f"{len(found)} computers ({added} new, {len(existing)} removed); "
                         f"{linked} have an agent")
    audit_service.log_action(db, "integration.sync", user, "integration", integration.id,
                             username=None if user else "system", details=result["message"])
    db.commit()
    return result


def sync_due(db: Session) -> int:
    """Scheduler entry point: sync enabled AD integrations whose interval has passed. Returns how many ran."""
    now = datetime.utcnow()
    ran = 0
    for i in db.query(Integration).filter(Integration.integration_type == "active_directory",
                                          Integration.is_enabled == True):  # noqa: E712
        try:
            hours = float(decrypt_config(i.config).get("sync_interval_hours") or DEFAULT_SYNC_HOURS)
        except (TypeError, ValueError):
            hours = DEFAULT_SYNC_HOURS
        due = now - timedelta(hours=max(hours, 0.25))
        # After a failure wait a full interval too: retrying a wrong password often could lock the account
        last_attempt = i.updated_at if i.status == "error" else i.last_sync
        if last_attempt and last_attempt > due:
            continue
        sync(db, i)
        ran += 1
    if not ran:
        # Agents register between syncs; keep links current without contacting the directory
        link_endpoints(db)
        db.commit()
    return ran


# ---------------------------------------------------------------- queries

def _stale_cutoff() -> datetime:
    return datetime.utcnow() - timedelta(days=STALE_DAYS)


def coverage_filter(coverage: str):
    """SQL condition for one coverage bucket. The buckets don't overlap."""
    unlinked_enabled = and_(DirectoryComputer.enabled == True, DirectoryComputer.endpoint_id.is_(None))  # noqa: E712
    recent = DirectoryComputer.last_logon >= _stale_cutoff()
    return {
        "managed": and_(DirectoryComputer.enabled == True, DirectoryComputer.endpoint_id.isnot(None)),  # noqa: E712
        "missing_agent": and_(unlinked_enabled, recent),
        "stale": and_(unlinked_enabled, or_(DirectoryComputer.last_logon.is_(None), ~recent)),
        "disabled": DirectoryComputer.enabled == False,  # noqa: E712
    }[coverage]


def coverage_of(c: DirectoryComputer) -> str:
    if not c.enabled:
        return "disabled"
    if c.endpoint_id:
        return "managed"
    return "missing_agent" if c.last_logon and c.last_logon >= _stale_cutoff() else "stale"


def list_computers(db: Session, search: Optional[str] = None, coverage: Optional[str] = None,
                   os: Optional[str] = None):
    q = db.query(DirectoryComputer).options(joinedload(DirectoryComputer.endpoint))
    if coverage:
        q = q.filter(coverage_filter(coverage))
    if search:
        like = f"%{search}%"
        q = q.filter(or_(DirectoryComputer.name.like(like), DirectoryComputer.dns_hostname.like(like),
                         DirectoryComputer.ou.like(like), DirectoryComputer.description.like(like)))
    if os:
        q = q.filter(DirectoryComputer.operating_system.like(f"%{os}%"))
    return q


def computer_out(c: DirectoryComputer) -> dict:
    ep = c.endpoint
    return {
        "id": c.id, "name": c.name, "dns_hostname": c.dns_hostname, "ou": c.ou,
        "distinguished_name": c.distinguished_name, "operating_system": c.operating_system,
        "os_version": c.os_version, "enabled": c.enabled, "last_logon": c.last_logon,
        "when_created": c.when_created, "description": c.description, "coverage": coverage_of(c),
        "endpoint_id": c.endpoint_id, "endpoint_status": ep.status if ep else None,
        "compliance_score": float(ep.compliance_score) if ep and ep.compliance_score is not None else None,
        "last_checkin": ep.last_checkin if ep else None, "last_seen": c.last_seen,
    }


def summary(db: Session) -> dict:
    counts = {k: db.query(func.count(DirectoryComputer.id)).filter(coverage_filter(k)).scalar()
              for k in ("managed", "missing_agent", "stale", "disabled")}
    linked_ids = db.query(DirectoryComputer.endpoint_id).filter(DirectoryComputer.endpoint_id.isnot(None))
    has_directory = db.query(DirectoryComputer.id).first() is not None
    not_in_directory = (db.query(func.count(Endpoint.id))
                        .filter(Endpoint.agent_id.isnot(None), Endpoint.status != "decommissioned",
                                ~Endpoint.id.in_(linked_ids)).scalar()) if has_directory else 0
    active = counts["managed"] + counts["missing_agent"]
    sources = [{"id": i.id, "name": i.name, "is_enabled": i.is_enabled, "status": i.status, "last_sync": i.last_sync,
                "error_message": i.error_message}
               for i in db.query(Integration).filter(Integration.integration_type == "active_directory")
               .order_by(Integration.name)]
    return {**counts, "total": sum(counts.values()), "agents_not_in_directory": not_in_directory,
            "coverage_percent": round(100 * counts["managed"] / active, 1) if active else None,
            "stale_days": STALE_DAYS, "sources": sources}


def agents_not_in_directory(db: Session) -> list:
    linked_ids = db.query(DirectoryComputer.endpoint_id).filter(DirectoryComputer.endpoint_id.isnot(None))
    rows = (db.query(Endpoint).filter(Endpoint.agent_id.isnot(None), Endpoint.status != "decommissioned",
                                      ~Endpoint.id.in_(linked_ids))
            .order_by(Endpoint.computer_name).limit(1000).all())
    return [{"id": e.id, "computer_name": e.computer_name, "domain_name": e.domain_name, "status": e.status,
             "last_checkin": e.last_checkin, "operating_system": e.operating_system} for e in rows]
