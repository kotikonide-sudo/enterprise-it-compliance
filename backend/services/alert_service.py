from datetime import datetime, timedelta
from typing import Optional
from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session
from models.alert import Alert, AlertNote
from models.endpoint import Endpoint
from models.user import User
from schemas.alert import AlertCreate, AlertUpdate
from services import audit_service, notification_service, settings_service

OPEN_STATES = ("open", "acknowledged", "investigating")


def get_alert(db: Session, alert_id: int) -> Alert:
    alert = db.get(Alert, alert_id)
    if not alert:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Alert not found")
    return alert


def alert_out(a: Alert) -> dict:
    return {
        "id": a.id, "alert_type": a.alert_type, "severity": a.severity, "title": a.title,
        "description": a.description, "endpoint_id": a.endpoint_id,
        "computer_name": a.endpoint.computer_name if a.endpoint else None, "policy_id": a.policy_id,
        "status": a.status, "assigned_to": a.assigned_to,
        "assignee_name": a.assignee.full_name if a.assignee else None,
        "acknowledged_by": a.acknowledged_by, "acknowledged_at": a.acknowledged_at, "resolved_at": a.resolved_at,
        "resolution_notes": a.resolution_notes, "is_muted": a.is_muted, "created_at": a.created_at,
        "updated_at": a.updated_at,
    }


def alert_detail_out(a: Alert) -> dict:
    out = alert_out(a)
    out["notes"] = [{"id": n.id, "alert_id": n.alert_id, "user_id": n.user_id,
                     "username": n.user.username if n.user else None, "note": n.note, "created_at": n.created_at}
                    for n in a.notes]
    return out


def list_alerts(db: Session, status_: Optional[str] = None, severity: Optional[str] = None,
                alert_type: Optional[str] = None, endpoint_id: Optional[int] = None,
                assigned_to: Optional[int] = None, search: Optional[str] = None,
                include_muted: bool = True, active_only: bool = False):
    q = db.query(Alert)
    if status_:
        q = q.filter(Alert.status.in_(status_.split(",")))
    if active_only:
        q = q.filter(Alert.status.in_(OPEN_STATES))
    if severity:
        q = q.filter(Alert.severity.in_(severity.split(",")))
    if alert_type:
        q = q.filter(Alert.alert_type == alert_type)
    if endpoint_id:
        q = q.filter(Alert.endpoint_id == endpoint_id)
    if assigned_to:
        q = q.filter(Alert.assigned_to == assigned_to)
    if not include_muted:
        q = q.filter(Alert.is_muted == False)
    if search:
        like = f"%{search}%"
        q = q.filter((Alert.title.like(like)) | (Alert.description.like(like)))
    return q.order_by(Alert.created_at.desc())


def raise_alert(db: Session, alert_type: str, severity: str, title: str, description: str = "",
                endpoint_id: Optional[int] = None, policy_id: Optional[int] = None, notify: bool = True) -> Optional[Alert]:
    """Create an alert unless an active one of the same type already exists for the endpoint/policy."""
    existing = (db.query(Alert)
                .filter(Alert.alert_type == alert_type, Alert.endpoint_id == endpoint_id,
                        Alert.policy_id == policy_id, Alert.status.in_(OPEN_STATES))
                .first())
    if existing:
        return None
    alert = Alert(alert_type=alert_type, severity=severity, title=title[:300], description=description,
                  endpoint_id=endpoint_id, policy_id=policy_id)
    db.add(alert)
    db.flush()
    if notify:
        notification_service.notify_alert(db, alert)
    return alert


def auto_resolve(db: Session, alert_type: str, endpoint_id: int, policy_id: Optional[int] = None) -> int:
    q = db.query(Alert).filter(Alert.alert_type == alert_type, Alert.endpoint_id == endpoint_id,
                               Alert.status.in_(OPEN_STATES))
    if policy_id is not None:
        q = q.filter(Alert.policy_id == policy_id)
    n = 0
    for a in q:
        a.status = "resolved"
        a.resolved_at = datetime.utcnow()
        a.resolution_notes = "Automatically resolved: condition cleared on agent check-in"
        n += 1
    return n


def _toggle(db: Session, condition: bool, alert_type: str, severity: str, title: str, description: str,
            endpoint: Endpoint, policy_id: Optional[int] = None):
    if condition:
        raise_alert(db, alert_type, severity, title, description, endpoint.id, policy_id)
    else:
        auto_resolve(db, alert_type, endpoint.id, policy_id)


def evaluate_endpoint(db: Session, endpoint: Endpoint) -> None:
    """Raise / clear telemetry-driven alerts after a check-in. Caller commits."""
    name = endpoint.computer_name
    av = endpoint.antivirus
    if av is not None:
        _toggle(db, not av.is_installed or av.service_status in ("stopped", "disabled"), "antivirus_disabled",
                "critical", f"Antivirus not running on {name}",
                f"Product: {av.product_name or 'none'}; service: {av.service_status}", endpoint)
        _toggle(db, av.is_installed and not av.real_time_protection, "realtime_protection_off", "high",
                f"Real-time protection disabled on {name}", "Real-time protection is turned off.", endpoint)
        _toggle(db, (av.threats_detected or 0) > 0, "threat_detected", "critical",
                f"{av.threats_detected} active threat(s) on {name}",
                "Antivirus reports active threats. Investigate and run a full scan.", endpoint)
        max_age = settings_service.get_int(db, "av_definition_max_age_days")
        outdated = av.definition_date is not None and av.definition_date < datetime.utcnow() - timedelta(days=max_age)
        _toggle(db, outdated, "av_definitions_outdated", "medium", f"Outdated AV definitions on {name}",
                f"Definitions dated {av.definition_date:%Y-%m-%d}" if av.definition_date else "", endpoint)

    fw = endpoint.firewall
    if fw is not None:
        off = [p for p, on in (("Domain", fw.domain_profile_enabled), ("Private", fw.private_profile_enabled),
                               ("Public", fw.public_profile_enabled)) if not on]
        _toggle(db, bool(off), "firewall_disabled", "high", f"Firewall profile(s) disabled on {name}",
                f"Disabled profiles: {', '.join(off)}", endpoint)

    sec = endpoint.device_security
    if sec is not None:
        bitlocker_needed = not settings_service.is_bitlocker_exempt(endpoint.computer_name,
                                                                    settings_service.bitlocker_exempt_patterns(db))
        _toggle(db, bitlocker_needed and sec.bitlocker_status in ("decrypted", "suspended"), "bitlocker_not_encrypted", "high",
                f"BitLocker {sec.bitlocker_status} on {name}", "System drive is not protected by BitLocker.", endpoint)
        max_admins = settings_service.get_int(db, "max_local_admins")
        admins = sec.local_admin_accounts or []
        _toggle(db, len(admins) > max_admins, "excessive_local_admins", "medium",
                f"{len(admins)} local administrators on {name}", ", ".join(admins), endpoint)

    threshold = float(settings_service.get_setting(db, "compliance_threshold") or 80)
    score = float(endpoint.compliance_score or 0)
    _toggle(db, score < threshold, "compliance_below_threshold", "medium" if score >= threshold - 20 else "high",
            f"{name} compliance {score:.0f}% below {threshold:.0f}% threshold",
            "Review the endpoint's compliance breakdown for failing categories.", endpoint)


def create_manual(db: Session, data: AlertCreate, user: User) -> Alert:
    alert = Alert(**data.model_dump())
    db.add(alert)
    db.flush()
    db.add(AlertNote(alert_id=alert.id, user_id=user.id, note=f"Incident created by {user.full_name}"))
    audit_service.log_action(db, "alert.create", user, "alert", alert.id, new_value=data.model_dump())
    notification_service.notify_alert(db, alert)
    db.refresh(alert)
    return alert


def update_alert(db: Session, alert: Alert, data: AlertUpdate, user: User) -> Alert:
    changes = data.model_dump(exclude_unset=True)
    before = {k: getattr(alert, k) for k in changes}
    new_status = changes.get("status")
    if new_status == "acknowledged" and not alert.acknowledged_at:
        alert.acknowledged_by, alert.acknowledged_at = user.id, datetime.utcnow()
    if new_status in ("resolved", "closed") and not alert.resolved_at:
        alert.resolved_at = datetime.utcnow()
    if new_status in OPEN_STATES:
        alert.resolved_at = None
    for k, v in changes.items():
        setattr(alert, k, v)
    if "assigned_to" in changes and changes["assigned_to"]:
        assignee = db.get(User, changes["assigned_to"])
        if not assignee:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Assignee not found")
        db.add(AlertNote(alert_id=alert.id, user_id=user.id, note=f"Assigned to {assignee.full_name}"))
    if new_status:
        db.add(AlertNote(alert_id=alert.id, user_id=user.id, note=f"Status changed to {new_status}"))
    audit_service.log_action(db, "alert.update", user, "alert", alert.id,
                             {k: str(v) for k, v in before.items()}, {k: str(v) for k, v in changes.items()})
    db.refresh(alert)
    return alert


def add_note(db: Session, alert: Alert, note: str, user: User) -> AlertNote:
    n = AlertNote(alert_id=alert.id, user_id=user.id, note=note)
    db.add(n)
    db.commit()
    db.refresh(n)
    return n


def bulk_action(db: Session, ids, action: str, user: User, resolution_notes: Optional[str] = None) -> int:
    alerts = db.query(Alert).filter(Alert.id.in_(ids)).all()
    now = datetime.utcnow()
    for a in alerts:
        if action == "acknowledge" and a.status == "open":
            a.status, a.acknowledged_by, a.acknowledged_at = "acknowledged", user.id, now
        elif action in ("resolve", "close"):
            a.status = "resolved" if action == "resolve" else "closed"
            a.resolved_at = a.resolved_at or now
            if resolution_notes:
                a.resolution_notes = resolution_notes
        elif action == "mute":
            a.is_muted = True
        elif action == "unmute":
            a.is_muted = False
    audit_service.log_action(db, f"alert.bulk.{action}", user, "alert", None, new_value={"ids": list(ids)})
    return len(alerts)


def overview(db: Session) -> dict:
    by_status = dict(db.query(Alert.status, func.count()).group_by(Alert.status).all())
    active = db.query(Alert).filter(Alert.status.in_(OPEN_STATES), Alert.is_muted == False)
    by_sev = dict(active.with_entities(Alert.severity, func.count()).group_by(Alert.severity).all())
    by_type = dict(active.with_entities(Alert.alert_type, func.count()).group_by(Alert.alert_type).all())
    resolved_7d = (db.query(func.count(Alert.id))
                   .filter(Alert.resolved_at >= datetime.utcnow() - timedelta(days=7)).scalar())
    return {"open": by_status.get("open", 0), "acknowledged": by_status.get("acknowledged", 0),
            "investigating": by_status.get("investigating", 0), "resolved_7d": resolved_7d or 0,
            "by_severity": by_sev, "by_type": by_type}


def run_escalations(db: Session) -> int:
    """Escalation rules live in system_settings['escalation_rules']."""
    rules = settings_service.get_setting(db, "escalation_rules") or []
    escalated = 0
    for rule in rules:
        cutoff = datetime.utcnow() - timedelta(minutes=int(rule.get("unacknowledged_minutes", 60)))
        stale = (db.query(Alert)
                 .filter(Alert.status == "open", Alert.severity == rule.get("severity"),
                         Alert.is_muted == False, Alert.created_at <= cutoff).all())
        for a in stale:
            marker = f"Escalated per {a.severity} rule"
            if any(n.note.startswith(marker) for n in a.notes):
                continue
            if rule.get("escalate_to_user_id"):
                a.assigned_to = rule["escalate_to_user_id"]
            if rule.get("notify_emails"):
                notification_service.send_email(
                    db, rule["notify_emails"], f"[ESCALATED] {a.title}",
                    f"Alert {a.id} has been open and unacknowledged since {a.created_at:%Y-%m-%d %H:%M} UTC.\n\n"
                    f"{a.description or ''}")
            # System note: attribute to assignee or first super admin
            author = a.assigned_to or db.query(User.id).order_by(User.id).limit(1).scalar()
            if author:
                db.add(AlertNote(alert_id=a.id, user_id=author, note=f"{marker} after {rule.get('unacknowledged_minutes')} min"))
            escalated += 1
    db.commit()
    return escalated
