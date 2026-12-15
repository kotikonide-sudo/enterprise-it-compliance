import csv
import io
import uuid
from datetime import datetime, timedelta
from typing import Dict, List, Optional
from fastapi import HTTPException, status
from jose import jwt
from sqlalchemy import func, or_
from sqlalchemy.orm import Session, joinedload
from models.alert import Alert
from models.antivirus import AntivirusStatus
from models.compliance import ComplianceHistory
from models.endpoint import AgentCommand, Endpoint
from models.firewall import FirewallStatus
from models.group import EndpointGroup, EndpointGroupMember
from models.patch import EndpointPatch, PatchInventory
from models.policy import Policy, PolicyResult
from models.security import DeviceSecurity
from models.settings import AgentVersion, Department
from models.software import SoftwareInventory, SoftwareList
from models.update import UpdateInventory
from models.usb import USBAllowlist, USBEvent
from models.user import User
from schemas.agent import AgentCheckinRequest, AgentRegisterRequest
from schemas.endpoint import EndpointCreate, EndpointUpdate
from config import settings
from services import (alert_service, audit_service, compliance_service, policy_service, settings_service,
                      usb_service, software_service)
from utils.helpers import model_to_dict, to_float
from utils.validators import normalize_mac

AGENT_TOKEN_DAYS = 365


def get_endpoint(db: Session, endpoint_id: int) -> Endpoint:
    ep = db.query(Endpoint).options(joinedload(Endpoint.department)).filter(Endpoint.id == endpoint_id).first()
    if not ep:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Endpoint not found")
    return ep


def list_endpoints(db: Session, search: Optional[str] = None, status_: Optional[str] = None,
                   department_id: Optional[int] = None, group_id: Optional[int] = None,
                   min_score: Optional[float] = None, max_score: Optional[float] = None,
                   compliance: Optional[str] = None, os: Optional[str] = None,
                   include_decommissioned: bool = False):
    q = db.query(Endpoint).options(joinedload(Endpoint.department))
    if status_:
        q = q.filter(Endpoint.status.in_(status_.split(",")))
    elif not include_decommissioned:
        q = q.filter(Endpoint.status != "decommissioned")
    if search:
        like = f"%{search}%"
        q = q.filter(or_(Endpoint.computer_name.like(like), Endpoint.asset_tag.like(like),
                         Endpoint.serial_number.like(like), Endpoint.ip_address.like(like),
                         Endpoint.logged_in_user.like(like)))
    if department_id:
        q = q.filter(Endpoint.department_id == department_id)
    if group_id:
        q = q.join(EndpointGroupMember, EndpointGroupMember.endpoint_id == Endpoint.id) \
             .filter(EndpointGroupMember.group_id == group_id)
    if min_score is not None:
        q = q.filter(Endpoint.compliance_score >= min_score)
    if max_score is not None:
        q = q.filter(Endpoint.compliance_score <= max_score)
    if compliance in ("compliant", "non_compliant"):
        threshold = float(settings_service.get_setting(db, "compliance_threshold") or 80)
        q = q.filter(Endpoint.compliance_score >= threshold if compliance == "compliant"
                     else Endpoint.compliance_score < threshold)
    if os:
        q = q.filter(Endpoint.operating_system.like(f"%{os}%"))
    return q


def stats(db: Session) -> dict:
    threshold = float(settings_service.get_setting(db, "compliance_threshold") or 80)
    counts = dict(db.query(Endpoint.status, func.count()).group_by(Endpoint.status).all())
    active = db.query(Endpoint).filter(Endpoint.status != "decommissioned")
    compliant = active.filter(Endpoint.compliance_score >= threshold).count()
    total = active.count()
    return {"total": total, "online": counts.get("online", 0), "offline": counts.get("offline", 0),
            "maintenance": counts.get("maintenance", 0), "decommissioned": counts.get("decommissioned", 0),
            "compliant": compliant, "non_compliant": total - compliant,
            "average_score": round(to_float(active.with_entities(func.avg(Endpoint.compliance_score)).scalar()), 2)}


def create_endpoint(db: Session, data: EndpointCreate, user: User) -> Endpoint:
    if data.asset_tag and db.query(Endpoint).filter(Endpoint.asset_tag == data.asset_tag).first():
        raise HTTPException(status.HTTP_409_CONFLICT, "Asset tag already exists")
    if data.department_id and not db.get(Department, data.department_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Department not found")
    payload = data.model_dump()
    payload["mac_address"] = normalize_mac(payload.get("mac_address"))
    ep = Endpoint(**payload, status="offline")
    db.add(ep)
    db.flush()
    audit_service.log_action(db, "endpoint.create", user, "endpoint", ep.id, new_value=model_to_dict(ep))
    return get_endpoint(db, ep.id)


def update_endpoint(db: Session, ep: Endpoint, data: EndpointUpdate, user: User) -> Endpoint:
    before = model_to_dict(ep)
    changes = data.model_dump(exclude_unset=True)
    if changes.get("asset_tag") and db.query(Endpoint).filter(Endpoint.asset_tag == changes["asset_tag"],
                                                              Endpoint.id != ep.id).first():
        raise HTTPException(status.HTTP_409_CONFLICT, "Asset tag already exists")
    if changes.get("department_id") and not db.get(Department, changes["department_id"]):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Department not found")
    for k, v in changes.items():
        setattr(ep, k, v)
    audit_service.log_action(db, "endpoint.update", user, "endpoint", ep.id, before, model_to_dict(ep))
    return get_endpoint(db, ep.id)


def decommission(db: Session, ep: Endpoint, user: User) -> None:
    """Endpoints are retained for audit history; decommissioning revokes the agent and hides it."""
    before = model_to_dict(ep)
    ep.status = "decommissioned"
    ep.is_registered = False
    ep.agent_id = None
    db.query(AgentCommand).filter(AgentCommand.endpoint_id == ep.id, AgentCommand.status == "pending") \
        .update({AgentCommand.status: "cancelled"}, synchronize_session=False)
    for a in db.query(Alert).filter(Alert.endpoint_id == ep.id, Alert.status.in_(alert_service.OPEN_STATES)):
        a.status, a.resolved_at, a.resolution_notes = "closed", datetime.utcnow(), "Endpoint decommissioned"
    audit_service.log_action(db, "endpoint.decommission", user, "endpoint", ep.id, before, model_to_dict(ep))


def bulk_import(db: Session, content: bytes, user: User) -> dict:
    """CSV columns match EndpointCreate fields; 'department' may be given by name. Upserts on asset_tag."""
    text = content.decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(text))
    created = updated = 0
    errors: List[str] = []
    departments = {d.name.lower(): d.id for d in db.query(Department).all()}
    allowed = set(EndpointCreate.model_fields.keys())
    for i, row in enumerate(reader, start=2):
        row = {(k or "").strip().lower(): (v or "").strip() for k, v in row.items()}
        if not row.get("computer_name"):
            errors.append(f"Row {i}: computer_name is required")
            continue
        if row.get("department") and not row.get("department_id"):
            dep_id = departments.get(row["department"].lower())
            if dep_id is None:
                errors.append(f"Row {i}: unknown department '{row['department']}'")
                continue
            row["department_id"] = dep_id
        values = {k: (v or None) for k, v in row.items() if k in allowed}
        if values.get("department_id"):
            try:
                values["department_id"] = int(values["department_id"])
            except ValueError:
                errors.append(f"Row {i}: department_id must be numeric")
                continue
        values["mac_address"] = normalize_mac(values.get("mac_address"))
        existing = db.query(Endpoint).filter(Endpoint.asset_tag == values["asset_tag"]).first() \
            if values.get("asset_tag") else None
        if existing:
            for k, v in values.items():
                if v is not None:
                    setattr(existing, k, v)
            updated += 1
        else:
            db.add(Endpoint(**values, status="offline"))
            created += 1
    audit_service.log_action(db, "endpoint.bulk_import", user, "endpoint", None,
                             new_value={"created": created, "updated": updated, "errors": len(errors)})
    return {"created": created, "updated": updated, "errors": errors}


def summary(db: Session, ep: Endpoint) -> dict:
    groups = (db.query(EndpointGroup).join(EndpointGroupMember, EndpointGroupMember.group_id == EndpointGroup.id)
              .filter(EndpointGroupMember.endpoint_id == ep.id).all())
    pending_updates = db.query(func.count(UpdateInventory.id)).filter(
        UpdateInventory.endpoint_id == ep.id, UpdateInventory.status.in_(["pending", "failed", "awaiting_reboot"])).scalar()
    missing_patches = db.query(func.count(EndpointPatch.id)).filter(
        EndpointPatch.endpoint_id == ep.id, EndpointPatch.status.in_(["missing", "failed"])).scalar()
    open_alerts = db.query(func.count(Alert.id)).filter(
        Alert.endpoint_id == ep.id, Alert.status.in_(alert_service.OPEN_STATES)).scalar()
    return {
        "endpoint": ep,
        "antivirus": model_to_dict(ep.antivirus) if ep.antivirus else None,
        "firewall": model_to_dict(ep.firewall) if ep.firewall else None,
        "security": model_to_dict(ep.device_security) if ep.device_security else None,
        "groups": [{"id": g.id, "name": g.name, "group_type": g.group_type} for g in groups],
        "pending_updates": pending_updates or 0,
        "missing_patches": missing_patches or 0,
        "open_alerts": open_alerts or 0,
        "category_scores": compliance_service.calculate_category_scores(db, ep),
    }


def endpoint_policies(db: Session, ep: Endpoint) -> List[dict]:
    """Effective policies plus their latest result for this endpoint."""
    latest = {r.policy_id: r for r in policy_service.latest_results_query(db).filter(PolicyResult.endpoint_id == ep.id)}
    out = []
    for p in policy_service.effective_policies_for_endpoint(db, ep):
        r = latest.get(p.id)
        out.append({"policy_id": p.id, "policy_identifier": p.policy_id, "name": p.name, "category": p.category,
                    "enforcement_mode": p.enforcement_mode, "version": p.version,
                    "is_compliant": r.is_compliant if r else None, "checked_at": r.checked_at if r else None,
                    "enforcement_status": r.enforcement_status if r else "pending",
                    "enforcement_message": r.enforcement_message if r else None,
                    "details": r.compliance_details if r else None})
    return out


def compliance_history(db: Session, ep: Endpoint, days: int = 30):
    return (db.query(ComplianceHistory)
            .filter(ComplianceHistory.endpoint_id == ep.id,
                    ComplianceHistory.recorded_at >= datetime.utcnow() - timedelta(days=days))
            .order_by(ComplianceHistory.recorded_at.asc()).all())


def queue_command(db: Session, endpoint_ids: List[int], command_type: str, parameters: dict,
                  user: Optional[User], expires_hours: int = 72) -> int:
    valid_ids = [i for (i,) in db.query(Endpoint.id).filter(Endpoint.id.in_(endpoint_ids or [-1]),
                                                            Endpoint.status != "decommissioned")]
    expires = datetime.utcnow() + timedelta(hours=expires_hours)
    for eid in valid_ids:
        db.add(AgentCommand(endpoint_id=eid, command_type=command_type, parameters=parameters,
                            created_by=user.id if user else None, expires_at=expires))
    audit_service.log_action(db, f"command.{command_type}", user, "endpoint", ",".join(map(str, valid_ids))[:100],
                             new_value={"endpoint_ids": valid_ids, "parameters": parameters})
    return len(valid_ids)


def list_commands(db: Session, ep: Endpoint, limit: int = 50):
    return (db.query(AgentCommand).filter(AgentCommand.endpoint_id == ep.id)
            .order_by(AgentCommand.created_at.desc()).limit(limit).all())


def mark_offline_endpoints(db: Session) -> int:
    minutes = settings_service.get_int(db, "offline_threshold_minutes")
    cutoff = datetime.utcnow() - timedelta(minutes=minutes)
    stale = db.query(Endpoint).filter(Endpoint.status == "online",
                                      or_(Endpoint.last_checkin.is_(None), Endpoint.last_checkin < cutoff)).all()
    for ep in stale:
        ep.status = "offline"
        alert_service.raise_alert(db, "endpoint_offline", "low", f"{ep.computer_name} stopped checking in",
                                  f"No check-in since {ep.last_checkin:%Y-%m-%d %H:%M} UTC" if ep.last_checkin else "",
                                  ep.id)
    db.query(AgentCommand).filter(AgentCommand.status.in_(["pending", "delivered"]),
                                  AgentCommand.expires_at.isnot(None),
                                  AgentCommand.expires_at < datetime.utcnow()) \
        .update({AgentCommand.status: "expired"}, synchronize_session=False)
    db.commit()
    return len(stale)


# ====================== Agent ingestion ======================

def register_agent(db: Session, data: AgentRegisterRequest) -> dict:
    ep = None
    if data.existing_agent_id:
        ep = db.query(Endpoint).filter(Endpoint.agent_id == data.existing_agent_id).first()
    if ep is None and data.serial_number:
        ep = db.query(Endpoint).filter(Endpoint.serial_number == data.serial_number).first()
    if ep is None and data.asset_tag:
        ep = db.query(Endpoint).filter(Endpoint.asset_tag == data.asset_tag).first()
    if ep is None:
        ep = db.query(Endpoint).filter(Endpoint.computer_name == data.computer_name,
                                       Endpoint.agent_id.is_(None), Endpoint.status != "decommissioned").first()
    is_new = ep is None
    if is_new:
        ep = Endpoint(computer_name=data.computer_name)
        db.add(ep)

    _apply_inventory(ep, data)
    if data.asset_tag and not ep.asset_tag:
        ep.asset_tag = data.asset_tag
    ep.agent_id = ep.agent_id or str(uuid.uuid4())
    ep.is_registered = True
    ep.status = "online"
    ep.last_checkin = datetime.utcnow()
    ep.registration_date = ep.registration_date or datetime.utcnow()
    db.flush()
    audit_service.log_action(db, "agent.register", None, "endpoint", ep.id, username=f"agent:{ep.computer_name}",
                             details="New endpoint" if is_new else "Re-registered existing endpoint")
    return {"endpoint_id": ep.id, "agent_id": ep.agent_id, "agent_token": _agent_token(ep),
            "checkin_interval": settings_service.get_int(db, "agent_checkin_interval")}


def _agent_token(ep: Endpoint) -> str:
    """Long-lived token distinct from user tokens (type=agent); revoked by clearing ep.agent_id."""
    payload = {"sub": str(ep.id), "agent_id": ep.agent_id, "type": "agent",
               "exp": datetime.utcnow() + timedelta(days=AGENT_TOKEN_DAYS)}
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def _apply_inventory(ep: Endpoint, inv) -> None:
    for field in ("computer_name", "serial_number", "manufacturer", "model", "operating_system", "windows_edition",
                  "windows_build", "ip_address", "domain_name", "logged_in_user", "agent_version"):
        val = getattr(inv, field, None)
        if val:
            setattr(ep, field, val)
    mac = normalize_mac(getattr(inv, "mac_address", None))
    if mac:
        ep.mac_address = mac


def _upsert_one(db: Session, model, endpoint_id: int, values: dict):
    row = db.query(model).filter(model.endpoint_id == endpoint_id).first()
    if row is None:
        row = model(endpoint_id=endpoint_id)
        db.add(row)
    for k, v in values.items():
        setattr(row, k, v)
    row.checked_at = datetime.utcnow()
    return row


def ingest_checkin(db: Session, ep: Endpoint, data: AgentCheckinRequest) -> dict:
    now = datetime.utcnow()
    _apply_inventory(ep, data.inventory)
    ep.last_checkin = now
    if ep.status in ("offline", "online"):
        ep.status = "online"
    alert_service.auto_resolve(db, "endpoint_offline", ep.id)

    if data.antivirus:
        av_values = data.antivirus.model_dump()
        # Security Center only says "definitions current"; record that as confirmed-current at check-in time
        if av_values.pop("definitions_up_to_date") and not av_values.get("definition_date"):
            av_values["definition_date"] = now
        av = _upsert_one(db, AntivirusStatus, ep.id, av_values)
        max_age = settings_service.get_int(db, "av_definition_max_age_days")
        av.is_compliant = bool(av.is_installed and av.real_time_protection and av.service_status == "running"
                               and av.definition_date and av.definition_date >= now - timedelta(days=max_age))
    if data.firewall:
        fw = _upsert_one(db, FirewallStatus, ep.id, data.firewall.model_dump())
        fw.is_compliant = bool(fw.domain_profile_enabled and fw.private_profile_enabled and fw.public_profile_enabled)
    if data.security:
        sec = _upsert_one(db, DeviceSecurity, ep.id, data.security.model_dump())
        bitlocker_ok = sec.bitlocker_status == "encrypted" or settings_service.is_bitlocker_exempt(
            ep.computer_name, settings_service.bitlocker_exempt_patterns(db))
        sec.is_compliant = bool(bitlocker_ok
                                and len(sec.local_admin_accounts or []) <= settings_service.get_int(db, "max_local_admins")
                                and 0 < (sec.screen_lock_timeout or 0) <= settings_service.get_int(db, "screen_lock_max_seconds"))

    if data.updates is not None:
        _sync_updates(db, ep.id, data.updates)
    if data.patches is not None:
        _sync_patches(db, ep.id, data.patches)
    if data.software is not None:
        _sync_software(db, ep, data.software)
    if data.usb_events:
        usb_service.ingest_events(db, ep, data.usb_events)
    if data.policy_results:
        _record_policy_results(db, ep, data.policy_results)
    for cr in data.command_results:
        cmd = db.query(AgentCommand).filter(AgentCommand.id == cr.id, AgentCommand.endpoint_id == ep.id).first()
        if cmd:
            cmd.status, cmd.result_message, cmd.completed_at = cr.status, cr.message, now

    result = compliance_service.update_endpoint_compliance(db, ep)
    alert_service.evaluate_endpoint(db, ep)

    commands = (db.query(AgentCommand)
                .filter(AgentCommand.endpoint_id == ep.id, AgentCommand.status == "pending",
                        or_(AgentCommand.expires_at.is_(None), AgentCommand.expires_at > now))
                .order_by(AgentCommand.id).all())
    for c in commands:
        c.status, c.delivered_at = "delivered", now

    from services import update_service  # imports this module, so not at top level
    current = db.query(AgentVersion).filter(AgentVersion.is_current == True).first()
    agent_update = None
    if current and ep.agent_version and current.version != ep.agent_version:
        agent_update = {"version": current.version, "download_url": current.download_url,
                        "is_mandatory": current.is_mandatory}

    response = {
        "endpoint_id": ep.id,
        "compliance_score": result["overall_score"],
        "checkin_interval": settings_service.get_int(db, "agent_checkin_interval"),
        "policies": [policy_service.policy_to_agent_payload(p)
                     for p in policy_service.effective_policies_for_endpoint(db, ep)],
        "commands": [{"id": c.id, "command_type": c.command_type, "parameters": c.parameters or {}} for c in commands],
        "usb_allowlist": usb_service.allowlist_for_endpoint(db, ep),
        "software_blocklist": [{"name": s.name, "publisher": s.publisher} for s in
                               db.query(SoftwareList).filter(SoftwareList.list_type == "block",
                                                             SoftwareList.is_active == True)],
        "maintenance_windows": update_service.windows_for_endpoint(db, ep.id),
        "agent_update": agent_update,
        "server_time": now,
    }
    db.commit()
    return response


def _sync_updates(db: Session, endpoint_id: int, updates) -> None:
    """Full snapshot: upsert reported updates, drop ones Windows Update no longer lists."""
    existing = {u.update_id: u for u in db.query(UpdateInventory).filter(UpdateInventory.endpoint_id == endpoint_id)}
    seen = set()
    for u in updates:
        seen.add(u.update_id)
        row = existing.get(u.update_id)
        if row is None:
            db.add(UpdateInventory(endpoint_id=endpoint_id, **u.model_dump()))
        else:
            for k, v in u.model_dump().items():
                setattr(row, k, v)
    for uid, row in existing.items():
        if uid not in seen:
            db.delete(row)


def _sync_patches(db: Session, endpoint_id: int, patches) -> None:
    catalog = {p.patch_id: p for p in db.query(PatchInventory).filter(
        PatchInventory.patch_id.in_([p.patch_id for p in patches] or ["-"]))}
    existing = {ep.patch_id: ep for ep in db.query(EndpointPatch).filter(EndpointPatch.endpoint_id == endpoint_id)}
    seen = set()
    for p in patches:
        cat = catalog.get(p.patch_id)
        if cat is None:
            cat = PatchInventory(patch_id=p.patch_id, title=p.title, kb_article=p.kb_article or p.patch_id,
                                 severity=p.severity, release_date=p.release_date, cve_ids=p.cve_ids)
            db.add(cat)
            db.flush()
            catalog[p.patch_id] = cat
        elif p.cve_ids and not cat.cve_ids:
            cat.cve_ids = p.cve_ids
        seen.add(cat.id)
        row = existing.get(cat.id)
        if row is None:
            row = EndpointPatch(endpoint_id=endpoint_id, patch_id=cat.id)
            db.add(row)
        row.status = p.status
        row.installed_date = p.installed_date
        row.failure_reason = p.failure_reason
    # Patches no longer reported (superseded / uninstalled product) become not_applicable, keeping history
    for pid, row in existing.items():
        if pid not in seen and row.status != "not_applicable":
            row.status = "not_applicable"


def _sync_software(db: Session, ep: Endpoint, software) -> None:
    db.query(SoftwareInventory).filter(SoftwareInventory.endpoint_id == ep.id).delete(synchronize_session=False)
    now = datetime.utcnow()
    for s in software:
        db.add(SoftwareInventory(endpoint_id=ep.id, detected_at=now, **s.model_dump()))
    db.flush()
    software_service.evaluate_blocklist(db, ep)


def _record_policy_results(db: Session, ep: Endpoint, results) -> None:
    policies = {p.policy_id: p for p in db.query(Policy).filter(Policy.policy_id.in_([r.policy_id for r in results]))}
    for r in results:
        p = policies.get(r.policy_id)
        if p is None:
            continue
        db.add(PolicyResult(policy_id=p.id, endpoint_id=ep.id, is_compliant=r.is_compliant,
                            compliance_details=r.details, enforcement_status=r.enforcement_status,
                            enforcement_message=r.enforcement_message, previous_value=r.previous_value,
                            current_value=r.current_value))
        if r.is_compliant:
            alert_service.auto_resolve(db, "policy_violation", ep.id, p.id)
        elif p.enforcement_mode != "audit":
            sev = "high" if p.enforcement_mode == "enforce" else "medium"
            alert_service.raise_alert(db, "policy_violation", sev, f"{ep.computer_name} violates '{p.name}'",
                                      r.enforcement_message or "", ep.id, p.id)
