from datetime import datetime, timedelta
from typing import List, Optional
from fastapi import HTTPException, status
from sqlalchemy import func, or_
from sqlalchemy.orm import Session
from models.endpoint import Endpoint
from models.policy import Policy, PolicyException
from models.usb import USBAllowlist, USBEvent
from models.user import User
from schemas.usb import USBAllowlistCreate, USBExceptionRequest
from services import alert_service, audit_service
from utils.helpers import model_to_dict
from utils.validators import normalize_usb_id


def event_out(e: USBEvent) -> dict:
    d = model_to_dict(e)
    d["event_time"] = e.event_time
    d["computer_name"] = e.endpoint.computer_name if e.endpoint else None
    return d


def list_events(db: Session, endpoint_id: Optional[int] = None, action: Optional[str] = None,
                is_authorized: Optional[bool] = None, device_type: Optional[str] = None,
                search: Optional[str] = None, start: Optional[datetime] = None, end: Optional[datetime] = None):
    q = db.query(USBEvent)
    if endpoint_id:
        q = q.filter(USBEvent.endpoint_id == endpoint_id)
    if action:
        q = q.filter(USBEvent.action.in_(action.split(",")))
    if is_authorized is not None:
        q = q.filter(USBEvent.is_authorized == is_authorized)
    if device_type:
        q = q.filter(USBEvent.device_type == device_type)
    if start:
        q = q.filter(USBEvent.event_time >= start)
    if end:
        q = q.filter(USBEvent.event_time <= end)
    if search:
        like = f"%{search}%"
        q = q.join(Endpoint, Endpoint.id == USBEvent.endpoint_id).filter(or_(
            USBEvent.device_name.like(like), USBEvent.serial_number.like(like), USBEvent.user_name.like(like),
            USBEvent.manufacturer.like(like), Endpoint.computer_name.like(like)))
    return q.order_by(USBEvent.event_time.desc())


def overview(db: Session) -> dict:
    now = datetime.utcnow()
    day = db.query(USBEvent).filter(USBEvent.event_time >= now - timedelta(days=1))
    week = db.query(USBEvent).filter(USBEvent.event_time >= now - timedelta(days=7))
    top = (week.join(Endpoint, Endpoint.id == USBEvent.endpoint_id)
           .with_entities(Endpoint.id, Endpoint.computer_name, func.count(USBEvent.id))
           .filter(USBEvent.is_authorized == False)
           .group_by(Endpoint.id, Endpoint.computer_name)
           .order_by(func.count(USBEvent.id).desc()).limit(5).all())
    return {
        "events_24h": day.count(),
        "blocked_24h": day.filter(USBEvent.action == "blocked").count(),
        "unauthorized_24h": day.filter(USBEvent.is_authorized == False).count(),
        "unique_devices_7d": week.with_entities(func.count(func.distinct(USBEvent.device_id))).scalar() or 0,
        "allowlisted_devices": db.query(USBAllowlist).filter(USBAllowlist.is_active == True).count(),
        "top_endpoints": [{"endpoint_id": i, "computer_name": n, "unauthorized_events": c} for i, n, c in top],
        "by_device_type": dict(week.with_entities(USBEvent.device_type, func.count()).group_by(USBEvent.device_type).all()),
    }


def _active_allowlist(db: Session):
    now = datetime.utcnow()
    return db.query(USBAllowlist).filter(USBAllowlist.is_active == True,
                                         or_(USBAllowlist.expires_at.is_(None), USBAllowlist.expires_at > now))


def allowlist_for_endpoint(db: Session, ep: Endpoint) -> List[dict]:
    """Entries the agent should honour. Empty allowed_departments = organisation-wide."""
    out = []
    for e in _active_allowlist(db):
        deps = e.allowed_departments or []
        if deps and ep.department_id not in deps:
            continue
        out.append({"device_id": e.device_id, "vendor_id": e.vendor_id, "product_id": e.product_id,
                    "serial_number": e.serial_number, "access_level": e.access_level})
    return out


def is_allowlisted(db: Session, ep: Endpoint, vendor_id, product_id, serial, device_id) -> bool:
    for e in allowlist_for_endpoint(db, ep):
        if e["access_level"] == "blocked":
            continue
        if e["device_id"] and device_id and e["device_id"].lower() == device_id.lower():
            return True
        if e["serial_number"] and serial and e["serial_number"] == serial:
            if not e["vendor_id"] or e["vendor_id"] == vendor_id:
                return True
        if e["vendor_id"] and e["product_id"] and not e["serial_number"] and not e["device_id"]:
            if e["vendor_id"] == vendor_id and e["product_id"] == product_id:
                return True
    return False


def ingest_events(db: Session, ep: Endpoint, events) -> None:
    for ev in events:
        vid, pid = normalize_usb_id(ev.vendor_id), normalize_usb_id(ev.product_id)
        authorized = ev.is_authorized or is_allowlisted(db, ep, vid, pid, ev.serial_number, ev.device_id)
        row = USBEvent(endpoint_id=ep.id, device_id=ev.device_id, device_name=ev.device_name,
                       device_type=ev.device_type, manufacturer=ev.manufacturer, serial_number=ev.serial_number,
                       vendor_id=vid, product_id=pid, action=ev.action, is_authorized=authorized,
                       user_name=ev.user_name, event_time=ev.event_time or datetime.utcnow())
        db.add(row)
        if ev.device_type == "storage" and not authorized:
            if ev.action == "blocked":
                alert_service.raise_alert(db, "usb_blocked", "low",
                                          f"Blocked USB storage on {ep.computer_name}",
                                          f"{ev.device_name or 'Unknown device'} (VID {vid} PID {pid} S/N {ev.serial_number}) "
                                          f"by {ev.user_name or 'unknown user'}", ep.id, notify=False)
            elif ev.action in ("connected", "allowed"):
                alert_service.raise_alert(db, "usb_unauthorized", "high",
                                          f"Unauthorized USB storage used on {ep.computer_name}",
                                          f"{ev.device_name or 'Unknown device'} (VID {vid} PID {pid} S/N {ev.serial_number}) "
                                          f"was mounted by {ev.user_name or 'unknown user'}", ep.id)


def list_allowlist(db: Session, include_inactive: bool = False, search: Optional[str] = None):
    q = db.query(USBAllowlist)
    if not include_inactive:
        q = q.filter(USBAllowlist.is_active == True)
    if search:
        like = f"%{search}%"
        q = q.filter(or_(USBAllowlist.description.like(like), USBAllowlist.serial_number.like(like),
                         USBAllowlist.device_id.like(like)))
    return q.order_by(USBAllowlist.created_at.desc())


def add_allowlist(db: Session, data: USBAllowlistCreate, user: User) -> USBAllowlist:
    values = data.model_dump()
    values["vendor_id"] = normalize_usb_id(values.get("vendor_id"))
    values["product_id"] = normalize_usb_id(values.get("product_id"))
    entry = USBAllowlist(**values, approved_by=user.id)
    db.add(entry)
    db.flush()
    audit_service.log_action(db, "usb.allowlist.add", user, "usb_allowlist", entry.id, new_value=model_to_dict(entry))
    db.refresh(entry)
    return entry


def update_allowlist(db: Session, entry_id: int, data: USBAllowlistCreate, user: User) -> USBAllowlist:
    entry = db.get(USBAllowlist, entry_id)
    if not entry:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Allowlist entry not found")
    before = model_to_dict(entry)
    values = data.model_dump()
    values["vendor_id"] = normalize_usb_id(values.get("vendor_id"))
    values["product_id"] = normalize_usb_id(values.get("product_id"))
    for k, v in values.items():
        setattr(entry, k, v)
    audit_service.log_action(db, "usb.allowlist.update", user, "usb_allowlist", entry.id, before, model_to_dict(entry))
    db.refresh(entry)
    return entry


def remove_allowlist(db: Session, entry_id: int, user: User) -> None:
    entry = db.get(USBAllowlist, entry_id)
    if not entry:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Allowlist entry not found")
    entry.is_active = False
    audit_service.log_action(db, "usb.allowlist.remove", user, "usb_allowlist", entry.id)


def request_exception(db: Session, data: USBExceptionRequest, user: User) -> dict:
    """
    A USB exception is an inactive, endpoint-department-scoped allowlist entry plus a
    pending PolicyException against the endpoint's USB policy (if any). Approving it
    activates the allowlist entry.
    """
    ep = db.get(Endpoint, data.endpoint_id)
    if not ep:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Endpoint not found")
    entry = USBAllowlist(device_id=data.device_id, vendor_id=normalize_usb_id(data.vendor_id),
                         product_id=normalize_usb_id(data.product_id), serial_number=data.serial_number,
                         description=f"[PENDING endpoint:{ep.id}] {data.reason}"[:255],
                         allowed_departments=[ep.department_id] if ep.department_id else [],
                         access_level=data.access_level, expires_at=data.expires_at, is_active=False)
    db.add(entry)
    db.flush()
    audit_service.log_action(db, "usb.exception.request", user, "usb_allowlist", entry.id,
                             new_value={"endpoint_id": ep.id, "reason": data.reason})
    return {"allowlist_id": entry.id, "status": "pending"}


def pending_exceptions(db: Session):
    return (db.query(USBAllowlist).filter(USBAllowlist.is_active == False,
                                          USBAllowlist.description.like("[PENDING%"))
            .order_by(USBAllowlist.created_at.desc()))


def decide_exception(db: Session, entry_id: int, approve: bool, user: User) -> USBAllowlist:
    entry = db.get(USBAllowlist, entry_id)
    if not entry or not (entry.description or "").startswith("[PENDING"):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Pending USB exception not found")
    tag_end = entry.description.index("]") + 1
    reason = entry.description[tag_end:].strip()
    entry.description = (f"[APPROVED] {reason}" if approve else f"[REJECTED] {reason}")[:255]
    entry.is_active = approve
    entry.approved_by = user.id
    audit_service.log_action(db, "usb.exception." + ("approve" if approve else "reject"), user,
                             "usb_allowlist", entry.id)
    db.refresh(entry)
    return entry
