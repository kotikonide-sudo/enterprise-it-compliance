"""
Compliance scoring.

Each category is scored 0-100 from the latest agent telemetry. The overall score is the
weighted mean (compliance_weights) over categories that have data for the endpoint;
categories with no data are left out of the denominator so a fresh endpoint isn't
penalised for checks that haven't reported yet.
"""
from datetime import datetime, timedelta
from typing import Dict, List, Optional
from sqlalchemy import func, case
from sqlalchemy.orm import Session
from models.antivirus import AntivirusStatus
from models.compliance import ComplianceHistory, ComplianceWeight
from models.endpoint import Endpoint
from models.firewall import FirewallStatus
from models.patch import EndpointPatch, PatchInventory
from models.policy import PolicyResult, Policy
from models.security import DeviceSecurity
from models.settings import Department
from models.update import UpdateInventory
from models.usb import USBEvent
from models.alert import Alert
from services import settings_service
from utils.helpers import to_float

PATCH_SEVERITY_WEIGHT = {"critical": 4, "high": 3, "medium": 2, "low": 1}


def _pct(passed: int, total: int) -> Optional[float]:
    return round(100.0 * passed / total, 2) if total else None


def score_antivirus(av: Optional[AntivirusStatus], max_def_age: int, max_scan_age: int) -> Optional[float]:
    if av is None:
        return None
    now = datetime.utcnow()
    checks = [
        av.is_installed,
        av.real_time_protection,
        av.service_status == "running",
        av.definition_date is not None and av.definition_date >= now - timedelta(days=max_def_age),
    ]
    if scan_is_tracked(av):
        checks.append(av.last_scan_date is not None and av.last_scan_date >= now - timedelta(days=max_scan_age))
    return _pct(sum(bool(c) for c in checks), len(checks))


def scan_is_tracked(av: AntivirusStatus) -> bool:
    """Third-party EDR products (reported via Security Center) don't expose scan history; don't fail them for it."""
    return av.last_scan_type != "none" or "defender" in (av.product_name or "").lower()


def score_firewall(fw: Optional[FirewallStatus]) -> Optional[float]:
    if fw is None:
        return None
    checks = [fw.domain_profile_enabled, fw.private_profile_enabled, fw.public_profile_enabled]
    # Public profile must also block inbound by default
    checks.append((fw.public_inbound_action or "").lower() == "block")
    return _pct(sum(bool(c) for c in checks), len(checks))


def score_bitlocker(sec: Optional[DeviceSecurity]) -> Optional[float]:
    if sec is None or sec.bitlocker_status == "unknown":
        return None
    if sec.bitlocker_status == "encrypted":
        return 100.0
    if sec.bitlocker_status == "encrypting":
        return float(min(max(sec.bitlocker_percentage or 0, 0), 99))
    return 0.0


def score_account_security(sec: Optional[DeviceSecurity], max_admins: int, max_lock: int) -> Optional[float]:
    if sec is None:
        return None
    admins = sec.local_admin_accounts or []
    tpm = None if sec.tpm_present is None or sec.tpm_enabled is None else (sec.tpm_present and sec.tpm_enabled)
    checks = [
        len(admins) <= max_admins,
        sec.laps_configured,
        0 < (sec.screen_lock_timeout or 0) <= max_lock,
        tpm,
        sec.secure_boot_enabled,
    ]
    # None = the agent couldn't determine it (e.g. not elevated); leave it out rather than fail it
    known = [bool(c) for c in checks if c is not None]
    return _pct(sum(known), len(known))


def score_windows_update(db: Session, endpoint_id: int) -> Optional[float]:
    rows = (db.query(UpdateInventory.status, func.count())
            .filter(UpdateInventory.endpoint_id == endpoint_id,
                    UpdateInventory.classification.in_(["security", "critical"]),
                    UpdateInventory.status != "not_applicable")
            .group_by(UpdateInventory.status).all())
    counts = dict(rows)
    total = sum(counts.values())
    if not total:
        # Agent reported no applicable security updates at all → fully up to date if it has checked in
        return 100.0 if db.query(UpdateInventory.id).filter(UpdateInventory.endpoint_id == endpoint_id).first() else None
    return _pct(counts.get("installed", 0), total)


def score_security_patch(db: Session, endpoint_id: int) -> Optional[float]:
    rows = (db.query(EndpointPatch.status, PatchInventory.severity)
            .join(PatchInventory, PatchInventory.id == EndpointPatch.patch_id)
            .filter(EndpointPatch.endpoint_id == endpoint_id, EndpointPatch.status != "not_applicable",
                    PatchInventory.is_superseded == False)
            .all())
    if not rows:
        return None
    total = sum(PATCH_SEVERITY_WEIGHT.get(sev, 1) for _, sev in rows)
    installed = sum(PATCH_SEVERITY_WEIGHT.get(sev, 1) for st, sev in rows if st == "installed")
    return round(100.0 * installed / total, 2)


def score_usb(db: Session, endpoint_id: int) -> Optional[float]:
    since = datetime.utcnow() - timedelta(days=7)
    # Unauthorized device that was NOT blocked = control failure
    breaches = (db.query(func.count(USBEvent.id))
                .filter(USBEvent.endpoint_id == endpoint_id, USBEvent.event_time >= since,
                        USBEvent.is_authorized == False, USBEvent.action.in_(["connected", "allowed"]),
                        USBEvent.device_type == "storage")
                .scalar())
    usb_policy = _policy_category_score(db, endpoint_id, "usb")
    if usb_policy is not None:
        return 0.0 if breaches else usb_policy
    return 0.0 if breaches else 100.0


def _policy_category_score(db: Session, endpoint_id: int, category: str) -> Optional[float]:
    """Latest result per policy in this category for the endpoint."""
    latest = (db.query(PolicyResult.policy_id, func.max(PolicyResult.id).label("rid"))
              .join(Policy, Policy.id == PolicyResult.policy_id)
              .filter(PolicyResult.endpoint_id == endpoint_id, Policy.category == category, Policy.is_enabled == True)
              .group_by(PolicyResult.policy_id).subquery())
    rows = db.query(PolicyResult.is_compliant).join(latest, PolicyResult.id == latest.c.rid).all()
    if not rows:
        return None
    return _pct(sum(1 for (c,) in rows if c), len(rows))


def calculate_category_scores(db: Session, endpoint: Endpoint) -> Dict[str, Optional[float]]:
    max_def_age = settings_service.get_int(db, "av_definition_max_age_days")
    max_scan_age = settings_service.get_int(db, "av_scan_max_age_days")
    max_admins = settings_service.get_int(db, "max_local_admins")
    max_lock = settings_service.get_int(db, "screen_lock_max_seconds")

    scores = {
        "antivirus": score_antivirus(endpoint.antivirus, max_def_age, max_scan_age),
        "firewall": score_firewall(endpoint.firewall),
        "bitlocker": score_bitlocker(endpoint.device_security),
        "account_security": score_account_security(endpoint.device_security, max_admins, max_lock),
        "windows_update": score_windows_update(db, endpoint.id),
        "security_patch": score_security_patch(db, endpoint.id),
        "usb": score_usb(db, endpoint.id),
    }
    exempt = settings_service.is_bitlocker_exempt(endpoint.computer_name, settings_service.bitlocker_exempt_patterns(db))
    # Policy results can only lower a telemetry score: a failing enforced policy is a failing category
    for category in list(scores.keys()):
        if category == "bitlocker" and exempt:
            scores[category] = None  # not required on this machine: left out of the weighted score
            continue
        policy_score = _policy_category_score(db, endpoint.id, category) if category != "usb" else None
        if policy_score is not None:
            scores[category] = policy_score if scores[category] is None else min(scores[category], policy_score)
    return scores


def weighted_score(db: Session, category_scores: Dict[str, Optional[float]]) -> float:
    weights = {w.category: to_float(w.weight) for w in db.query(ComplianceWeight).filter(ComplianceWeight.is_enabled == True)}
    total_w = 0.0
    acc = 0.0
    for cat, score in category_scores.items():
        w = weights.get(cat, 0.0)
        if score is None or w <= 0:
            continue
        total_w += w
        acc += w * score
    return round(acc / total_w, 2) if total_w else 0.0


def update_endpoint_compliance(db: Session, endpoint: Endpoint, force_history: bool = False) -> Dict:
    db.flush()
    db.refresh(endpoint)
    category_scores = calculate_category_scores(db, endpoint)
    overall = weighted_score(db, category_scores)
    endpoint.compliance_score = overall

    interval = settings_service.get_int(db, "compliance_history_interval_minutes")
    last = (db.query(ComplianceHistory.recorded_at)
            .filter(ComplianceHistory.endpoint_id == endpoint.id)
            .order_by(ComplianceHistory.recorded_at.desc()).first())
    if force_history or last is None or last[0] <= datetime.utcnow() - timedelta(minutes=interval):
        db.add(ComplianceHistory(endpoint_id=endpoint.id, overall_score=overall, category_scores=category_scores))
    return {"overall_score": overall, "category_scores": category_scores}


def breakdown(db: Session, endpoint: Endpoint) -> Dict:
    scores = calculate_category_scores(db, endpoint)
    thresholds = {w.category: to_float(w.threshold) for w in db.query(ComplianceWeight).all()}
    failing = [c for c, s in scores.items() if s is not None and s < thresholds.get(c, 80)]
    return {"endpoint_id": endpoint.id, "overall_score": weighted_score(db, scores),
            "category_scores": scores, "failing_categories": failing}


def recalculate_all(db: Session) -> int:
    count = 0
    for ep in db.query(Endpoint).filter(Endpoint.status != "decommissioned").yield_per(200):
        update_endpoint_compliance(db, ep)
        count += 1
        if count % 200 == 0:
            db.commit()
    db.commit()
    return count


# ---------- Dashboard aggregates ----------

def _active_endpoints(db: Session):
    return db.query(Endpoint).filter(Endpoint.status != "decommissioned")


def dashboard_summary(db: Session) -> Dict:
    threshold = float(settings_service.get_setting(db, "compliance_threshold") or 80)
    status_counts = dict(db.query(Endpoint.status, func.count()).group_by(Endpoint.status).all())
    active = _active_endpoints(db)
    total_active = active.count()
    compliant = active.filter(Endpoint.compliance_score >= threshold).count()
    avg = to_float(active.with_entities(func.avg(Endpoint.compliance_score)).scalar())

    av_total = db.query(AntivirusStatus).count()
    av_bad = db.query(AntivirusStatus).filter((AntivirusStatus.is_compliant == False)).count()
    fw_bad = db.query(FirewallStatus).filter(FirewallStatus.is_compliant == False).count()
    bl_bad = (db.query(DeviceSecurity).join(Endpoint, Endpoint.id == DeviceSecurity.endpoint_id)
              .filter(DeviceSecurity.bitlocker_status.in_(["decrypted", "suspended"]),
                      ~settings_service.bitlocker_exempt_clause(Endpoint.computer_name,
                                                                settings_service.bitlocker_exempt_patterns(db)))
              .count())
    threats = to_float(db.query(func.coalesce(func.sum(AntivirusStatus.threats_detected), 0)).scalar())
    missing_critical = (db.query(func.count(func.distinct(EndpointPatch.endpoint_id)))
                        .join(PatchInventory, PatchInventory.id == EndpointPatch.patch_id)
                        .filter(EndpointPatch.status == "missing", PatchInventory.severity == "critical").scalar())
    pending_reboot = (db.query(func.count(func.distinct(UpdateInventory.endpoint_id)))
                      .filter(UpdateInventory.status == "awaiting_reboot").scalar())
    usb_blocked_24h = (db.query(func.count(USBEvent.id))
                       .filter(USBEvent.action == "blocked", USBEvent.event_time >= datetime.utcnow() - timedelta(days=1))
                       .scalar())

    alert_rows = dict(db.query(Alert.severity, func.count())
                      .filter(Alert.status.in_(["open", "acknowledged", "investigating"]), Alert.is_muted == False)
                      .group_by(Alert.severity).all())

    category = latest_category_averages(db)
    return {
        "endpoints": {
            "total": total_active,
            "online": status_counts.get("online", 0),
            "offline": status_counts.get("offline", 0),
            "maintenance": status_counts.get("maintenance", 0),
            "decommissioned": status_counts.get("decommissioned", 0),
            "compliant": compliant,
            "non_compliant": total_active - compliant,
        },
        "average_compliance": round(avg, 2),
        "compliance_threshold": threshold,
        "security": {
            "antivirus_reporting": av_total,
            "antivirus_issues": av_bad,
            "firewall_issues": fw_bad,
            "bitlocker_issues": bl_bad,
            "threats_detected": int(threats),
            "missing_critical_patches": missing_critical or 0,
            "pending_reboot": pending_reboot or 0,
            "usb_blocked_24h": usb_blocked_24h or 0,
        },
        "alerts": {
            "critical": alert_rows.get("critical", 0),
            "high": alert_rows.get("high", 0),
            "medium": alert_rows.get("medium", 0),
            "low": alert_rows.get("low", 0),
            "total_open": sum(alert_rows.values()),
        },
        "category_compliance": category,
        "generated_at": datetime.utcnow(),
    }


def latest_category_averages(db: Session) -> Dict[str, float]:
    """Average of each category across each endpoint's most recent history row."""
    latest = (db.query(ComplianceHistory.endpoint_id, func.max(ComplianceHistory.id).label("hid"))
              .group_by(ComplianceHistory.endpoint_id).subquery())
    rows = (db.query(ComplianceHistory.category_scores)
            .join(latest, ComplianceHistory.id == latest.c.hid)
            .join(Endpoint, Endpoint.id == ComplianceHistory.endpoint_id)
            .filter(Endpoint.status != "decommissioned").all())
    sums: Dict[str, float] = {}
    counts: Dict[str, int] = {}
    for (scores,) in rows:
        for cat, val in (scores or {}).items():
            if val is None:
                continue
            sums[cat] = sums.get(cat, 0.0) + float(val)
            counts[cat] = counts.get(cat, 0) + 1
    return {cat: round(sums[cat] / counts[cat], 2) for cat in sums}


def compliance_trend(db: Session, days: int = 30, department_id: Optional[int] = None,
                     group_endpoint_ids: Optional[List[int]] = None) -> List[Dict]:
    threshold = float(settings_service.get_setting(db, "compliance_threshold") or 80)
    since = datetime.utcnow() - timedelta(days=days)
    day = func.date(ComplianceHistory.recorded_at)
    q = (db.query(day.label("d"), ComplianceHistory.endpoint_id, func.avg(ComplianceHistory.overall_score))
         .filter(ComplianceHistory.recorded_at >= since))
    if department_id:
        q = q.join(Endpoint, Endpoint.id == ComplianceHistory.endpoint_id).filter(Endpoint.department_id == department_id)
    if group_endpoint_ids is not None:
        q = q.filter(ComplianceHistory.endpoint_id.in_(group_endpoint_ids or [-1]))
    per_endpoint_day = q.group_by(day, ComplianceHistory.endpoint_id).all()

    buckets: Dict[str, List[float]] = {}
    for d, _eid, avg in per_endpoint_day:
        buckets.setdefault(str(d), []).append(to_float(avg))
    return [
        {"date": d, "average_score": round(sum(v) / len(v), 2),
         "compliant": sum(1 for s in v if s >= threshold), "non_compliant": sum(1 for s in v if s < threshold)}
        for d, v in sorted(buckets.items())
    ]


def department_compliance(db: Session) -> List[Dict]:
    threshold = float(settings_service.get_setting(db, "compliance_threshold") or 80)
    rows = (db.query(Endpoint.department_id, Department.name, func.count(Endpoint.id),
                     func.avg(Endpoint.compliance_score),
                     func.sum(case((Endpoint.compliance_score >= threshold, 1), else_=0)))
            .outerjoin(Department, Department.id == Endpoint.department_id)
            .filter(Endpoint.status != "decommissioned")
            .group_by(Endpoint.department_id, Department.name).all())
    return sorted([
        {"department_id": dep_id, "department_name": name or "Unassigned", "endpoint_count": cnt,
         "average_score": round(to_float(avg), 2), "compliant": int(comp or 0), "non_compliant": cnt - int(comp or 0)}
        for dep_id, name, cnt, avg, comp in rows
    ], key=lambda r: r["average_score"])


def recent_checkins(db: Session, limit: int = 10) -> List[Dict]:
    rows = (db.query(Endpoint).filter(Endpoint.last_checkin.isnot(None))
            .order_by(Endpoint.last_checkin.desc()).limit(limit).all())
    return [{"endpoint_id": e.id, "computer_name": e.computer_name, "last_checkin": e.last_checkin,
             "status": e.status, "compliance_score": to_float(e.compliance_score)} for e in rows]
