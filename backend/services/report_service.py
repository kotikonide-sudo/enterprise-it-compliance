"""
Report definitions. Each report returns (title, columns, headers, rows, summary) and is
rendered to csv / excel / pdf by utils.export. Used by the reports router (download)
and by the scheduler (email).
"""
from datetime import datetime, timedelta
from typing import Callable, Dict, Optional, Tuple
from apscheduler.triggers.cron import CronTrigger
from fastapi import HTTPException, status
from sqlalchemy.orm import Session, joinedload
from models.alert import Alert
from models.antivirus import AntivirusStatus
from models.endpoint import Endpoint
from models.firewall import FirewallStatus
from models.patch import EndpointPatch, PatchInventory
from models.security import DeviceSecurity
from models.settings import ScheduledReport
from models.software import SoftwareInventory
from models.usb import USBEvent
from models.user import User
from schemas.settings import ScheduledReportCreate
from services import audit_service, compliance_service, notification_service, settings_service
from utils import export
from utils.helpers import to_float
from utils.validators import validate_cron

ReportData = Tuple[str, list, list, list, dict]


def _endpoint_filter(q, params: dict):
    if params.get("department_id"):
        q = q.filter(Endpoint.department_id == int(params["department_id"]))
    return q.filter(Endpoint.status != "decommissioned")


def compliance_report(db: Session, params: dict) -> ReportData:
    threshold = float(settings_service.get_setting(db, "compliance_threshold") or 80)
    q = _endpoint_filter(db.query(Endpoint).options(joinedload(Endpoint.department)), params)
    if params.get("only_non_compliant"):
        q = q.filter(Endpoint.compliance_score < threshold)
    rows = []
    for e in q.order_by(Endpoint.compliance_score.asc()).all():
        cats = compliance_service.calculate_category_scores(db, e)
        rows.append({"computer_name": e.computer_name, "department": e.department.name if e.department else "",
                     "status": e.status, "score": f"{to_float(e.compliance_score):.1f}",
                     "compliant": to_float(e.compliance_score) >= threshold, "last_checkin": e.last_checkin,
                     **{c: ("n/a" if v is None else f"{v:.0f}") for c, v in cats.items()}})
    cats = ["antivirus", "firewall", "bitlocker", "account_security", "windows_update", "security_patch", "usb"]
    cols = ["computer_name", "department", "status", "score", "compliant", "last_checkin"] + cats
    headers = ["Computer", "Department", "Status", "Score", "Compliant", "Last check-in",
               "AV", "Firewall", "BitLocker", "Accounts", "Updates", "Patches", "USB"]
    compliant = sum(1 for r in rows if r["compliant"])
    summary = {"Endpoints": len(rows), "Compliant": compliant, "Non-compliant": len(rows) - compliant,
               "Threshold": f"{threshold:.0f}%",
               "Average score": f"{(sum(float(r['score']) for r in rows) / len(rows)) if rows else 0:.1f}%"}
    return "Compliance Report", cols, headers, rows, summary


def security_report(db: Session, params: dict) -> ReportData:
    q = _endpoint_filter(db.query(Endpoint).options(joinedload(Endpoint.antivirus), joinedload(Endpoint.firewall),
                                                    joinedload(Endpoint.device_security)), params)
    rows = []
    exempt_patterns = settings_service.bitlocker_exempt_patterns(db)
    for e in q.order_by(Endpoint.computer_name).all():
        av, fw, sec = e.antivirus, e.firewall, e.device_security
        exempt = settings_service.is_bitlocker_exempt(e.computer_name, exempt_patterns)
        rows.append({
            "computer_name": e.computer_name,
            "av_product": av.product_name if av else "",
            "av_realtime": av.real_time_protection if av else None,
            "av_definitions": av.definition_date if av else None,
            "threats": av.threats_detected if av else None,
            "firewall": ("All on" if fw and fw.domain_profile_enabled and fw.private_profile_enabled and fw.public_profile_enabled
                         else "Partial/Off" if fw else ""),
            "bitlocker": (f"{sec.bitlocker_status} (not required)" if exempt else sec.bitlocker_status) if sec else "",
            "tpm": (sec.tpm_present and sec.tpm_enabled) if sec else None,
            "secure_boot": sec.secure_boot_enabled if sec else None,
            "local_admins": len(sec.local_admin_accounts or []) if sec else None,
        })
    cols = list(rows[0].keys()) if rows else ["computer_name"]
    headers = ["Computer", "AV product", "Real-time", "Definitions", "Threats", "Firewall", "BitLocker", "TPM",
               "Secure Boot", "Local admins"][:len(cols)]
    summary = {"Endpoints": len(rows),
               "AV real-time off": sum(1 for r in rows if r.get("av_realtime") is False),
               "Firewall issues": sum(1 for r in rows if r.get("firewall") == "Partial/Off"),
               "Not encrypted": sum(1 for r in rows if r.get("bitlocker") in ("decrypted", "suspended"))}
    return "Security Posture Report", cols, headers, rows, summary


def patches_report(db: Session, params: dict) -> ReportData:
    q = (db.query(EndpointPatch).join(PatchInventory, PatchInventory.id == EndpointPatch.patch_id)
         .join(Endpoint, Endpoint.id == EndpointPatch.endpoint_id)
         .filter(EndpointPatch.status.in_(params.get("statuses") or ["missing", "failed", "pending"])))
    q = _endpoint_filter(q, params)
    if params.get("severity"):
        q = q.filter(PatchInventory.severity == params["severity"])
    rows = [{"computer_name": p.endpoint.computer_name, "patch": p.patch.patch_id, "title": p.patch.title,
             "severity": p.patch.severity, "status": p.status, "cves": ", ".join(p.patch.cve_ids or []),
             "detected_at": p.detected_at, "failure_reason": p.failure_reason}
            for p in q.order_by(PatchInventory.severity, Endpoint.computer_name).all()]
    cols = ["computer_name", "patch", "title", "severity", "status", "cves", "detected_at", "failure_reason"]
    headers = ["Computer", "Patch", "Title", "Severity", "Status", "CVEs", "Detected", "Failure reason"]
    return "Missing Patches Report", cols, headers, rows, {"Outstanding patch instances": len(rows)}


def usb_report(db: Session, params: dict) -> ReportData:
    days = int(params.get("days", 30))
    q = (db.query(USBEvent).join(Endpoint, Endpoint.id == USBEvent.endpoint_id)
         .filter(USBEvent.event_time >= datetime.utcnow() - timedelta(days=days)))
    if params.get("only_unauthorized"):
        q = q.filter(USBEvent.is_authorized == False)
    rows = [{"event_time": e.event_time, "computer_name": e.endpoint.computer_name, "user": e.user_name,
             "device": e.device_name, "type": e.device_type, "vid_pid": f"{e.vendor_id or ''}:{e.product_id or ''}",
             "serial": e.serial_number, "action": e.action, "authorized": e.is_authorized}
            for e in q.order_by(USBEvent.event_time.desc()).limit(10000).all()]
    cols = ["event_time", "computer_name", "user", "device", "type", "vid_pid", "serial", "action", "authorized"]
    headers = ["Time", "Computer", "User", "Device", "Type", "VID:PID", "Serial", "Action", "Authorized"]
    return f"USB Activity Report ({days} days)", cols, headers, rows, {
        "Events": len(rows), "Blocked": sum(1 for r in rows if r["action"] == "blocked"),
        "Unauthorized": sum(1 for r in rows if not r["authorized"])}


def software_report(db: Session, params: dict) -> ReportData:
    q = (db.query(SoftwareInventory).join(Endpoint, Endpoint.id == SoftwareInventory.endpoint_id)
         .filter(SoftwareInventory.is_system_component == False))
    q = _endpoint_filter(q, params)
    if params.get("search"):
        q = q.filter(SoftwareInventory.name.like(f"%{params['search']}%"))
    rows = [{"computer_name": s.endpoint.computer_name, "name": s.name, "version": s.version,
             "publisher": s.publisher, "install_date": s.install_date}
            for s in q.order_by(SoftwareInventory.name, Endpoint.computer_name).limit(50000).all()]
    cols = ["computer_name", "name", "version", "publisher", "install_date"]
    return "Software Inventory Report", cols, ["Computer", "Software", "Version", "Publisher", "Installed"], rows, \
        {"Install records": len(rows)}


def alerts_report(db: Session, params: dict) -> ReportData:
    days = int(params.get("days", 30))
    q = db.query(Alert).filter(Alert.created_at >= datetime.utcnow() - timedelta(days=days))
    if params.get("severity"):
        q = q.filter(Alert.severity == params["severity"])
    rows = [{"created_at": a.created_at, "severity": a.severity, "type": a.alert_type, "title": a.title,
             "computer_name": a.endpoint.computer_name if a.endpoint else "", "status": a.status,
             "resolved_at": a.resolved_at} for a in q.order_by(Alert.created_at.desc()).all()]
    cols = ["created_at", "severity", "type", "title", "computer_name", "status", "resolved_at"]
    return f"Alerts Report ({days} days)", cols, ["Created", "Severity", "Type", "Title", "Computer", "Status",
                                                  "Resolved"], rows, {"Alerts": len(rows)}


def endpoints_report(db: Session, params: dict) -> ReportData:
    q = _endpoint_filter(db.query(Endpoint).options(joinedload(Endpoint.department)), params)
    rows = [{"computer_name": e.computer_name, "asset_tag": e.asset_tag, "serial": e.serial_number,
             "model": f"{e.manufacturer or ''} {e.model or ''}".strip(), "os": e.operating_system,
             "build": e.windows_build, "ip": e.ip_address, "user": e.logged_in_user,
             "department": e.department.name if e.department else "", "status": e.status,
             "agent": e.agent_version, "last_checkin": e.last_checkin}
            for e in q.order_by(Endpoint.computer_name).all()]
    cols = list(rows[0].keys()) if rows else ["computer_name"]
    headers = ["Computer", "Asset tag", "Serial", "Model", "OS", "Build", "IP", "User", "Department", "Status",
               "Agent", "Last check-in"][:len(cols)]
    return "Endpoint Inventory", cols, headers, rows, {"Endpoints": len(rows)}


REPORTS: Dict[str, Callable[[Session, dict], ReportData]] = {
    "compliance": compliance_report,
    "security": security_report,
    "patches": patches_report,
    "usb": usb_report,
    "software": software_report,
    "alerts": alerts_report,
    "endpoints": endpoints_report,
}


def build(db: Session, report_type: str, params: Optional[dict] = None) -> ReportData:
    fn = REPORTS.get(report_type)
    if not fn:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Unknown report type '{report_type}'")
    return fn(db, params or {})


def generate(db: Session, report_type: str, fmt: str, params: Optional[dict] = None) -> Tuple[bytes, str]:
    title, cols, headers, rows, summary = build(db, report_type, params)
    return export.render(fmt, cols, rows, headers, title=title, summary=summary), title


def preview(db: Session, report_type: str, params: Optional[dict] = None, limit: int = 100) -> dict:
    title, cols, headers, rows, summary = build(db, report_type, params)
    return {"title": title, "columns": cols, "headers": headers, "rows": rows[:limit], "total_rows": len(rows),
            "summary": summary}


# ---------- Scheduled reports ----------

def _next_run(cron: str) -> Optional[datetime]:
    trig = CronTrigger.from_crontab(cron, timezone="UTC")
    nxt = trig.get_next_fire_time(None, datetime.now(trig.timezone))
    return nxt.replace(tzinfo=None) if nxt else None


def create_scheduled(db: Session, data: ScheduledReportCreate, user: User) -> ScheduledReport:
    if not validate_cron(data.schedule_cron):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "schedule_cron must have 5 fields")
    try:
        nxt = _next_run(data.schedule_cron)
    except ValueError as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"Invalid cron expression: {e}")
    r = ScheduledReport(**data.model_dump(), created_by=user.id, next_run=nxt)
    db.add(r)
    db.flush()
    audit_service.log_action(db, "report.schedule.create", user, "scheduled_report", r.id, new_value=data.model_dump())
    db.refresh(r)
    return r


def update_scheduled(db: Session, r: ScheduledReport, data: ScheduledReportCreate, user: User) -> ScheduledReport:
    try:
        nxt = _next_run(data.schedule_cron)
    except ValueError as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"Invalid cron expression: {e}")
    for k, v in data.model_dump().items():
        setattr(r, k, v)
    r.next_run = nxt
    audit_service.log_action(db, "report.schedule.update", user, "scheduled_report", r.id, new_value=data.model_dump())
    db.refresh(r)
    return r


def run_scheduled(db: Session, r: ScheduledReport) -> bool:
    content, title = generate(db, r.report_type, r.output_format, r.parameters)
    filename = f"{r.report_type}_{datetime.utcnow():%Y%m%d}.{export.EXTENSIONS[r.output_format]}"
    sent = notification_service.send_email(
        db, r.recipients or [], f"[Scheduled] {r.name}",
        f"Attached: {title}, generated {datetime.utcnow():%Y-%m-%d %H:%M} UTC.",
        attachment=(filename, content, export.MEDIA_TYPES[r.output_format]))
    r.last_run = datetime.utcnow()
    r.next_run = _next_run(r.schedule_cron)
    db.commit()
    return sent


def run_due_reports(db: Session) -> int:
    now = datetime.utcnow()
    due = db.query(ScheduledReport).filter(ScheduledReport.is_enabled == True, ScheduledReport.next_run <= now).all()
    for r in due:
        run_scheduled(db, r)
    return len(due)
