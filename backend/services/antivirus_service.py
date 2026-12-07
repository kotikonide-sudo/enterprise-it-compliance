from datetime import datetime, timedelta
from typing import List, Optional
from fastapi import HTTPException, status
from sqlalchemy import func, or_
from sqlalchemy.orm import Session
from models.antivirus import AntivirusStatus
from models.endpoint import Endpoint
from models.user import User
from services import endpoint_service, settings_service
from utils.helpers import model_to_dict

# Mirrors compliance_service.scan_is_tracked: EDR products via Security Center have no scan history
SCAN_TRACKED = or_(AntivirusStatus.last_scan_type != "none", AntivirusStatus.product_name.like("%efender%"))


def av_out(a: AntivirusStatus) -> dict:
    d = model_to_dict(a)
    d.update(definition_date=a.definition_date, last_scan_date=a.last_scan_date, checked_at=a.checked_at,
             computer_name=a.endpoint.computer_name if a.endpoint else None,
             definition_age_days=(datetime.utcnow() - a.definition_date).days if a.definition_date else None)
    return d


def list_status(db: Session, issue: Optional[str] = None, search: Optional[str] = None,
                is_compliant: Optional[bool] = None):
    q = (db.query(AntivirusStatus).join(Endpoint, Endpoint.id == AntivirusStatus.endpoint_id)
         .filter(Endpoint.status != "decommissioned"))
    now = datetime.utcnow()
    if issue == "unprotected":
        q = q.filter(or_(AntivirusStatus.is_installed == False, AntivirusStatus.service_status != "running"))
    elif issue == "realtime_off":
        q = q.filter(AntivirusStatus.real_time_protection == False)
    elif issue == "outdated":
        days = settings_service.get_int(db, "av_definition_max_age_days")
        q = q.filter(or_(AntivirusStatus.definition_date.is_(None), AntivirusStatus.definition_date < now - timedelta(days=days)))
    elif issue == "no_scan":
        days = settings_service.get_int(db, "av_scan_max_age_days")
        q = q.filter(SCAN_TRACKED, or_(AntivirusStatus.last_scan_date.is_(None), AntivirusStatus.last_scan_date < now - timedelta(days=days)))
    elif issue == "threats":
        q = q.filter(AntivirusStatus.threats_detected > 0)
    if is_compliant is not None:
        q = q.filter(AntivirusStatus.is_compliant == is_compliant)
    if search:
        q = q.filter(or_(Endpoint.computer_name.like(f"%{search}%"), AntivirusStatus.product_name.like(f"%{search}%")))
    return q.order_by(AntivirusStatus.is_compliant.asc(), Endpoint.computer_name)


def overview(db: Session) -> dict:
    now = datetime.utcnow()
    def_days = settings_service.get_int(db, "av_definition_max_age_days")
    scan_days = settings_service.get_int(db, "av_scan_max_age_days")
    base = (db.query(AntivirusStatus).join(Endpoint, Endpoint.id == AntivirusStatus.endpoint_id)
            .filter(Endpoint.status != "decommissioned"))
    total = base.count()
    protected = base.filter(AntivirusStatus.is_installed == True, AntivirusStatus.real_time_protection == True,
                            AntivirusStatus.service_status == "running").count()
    return {
        "total_reporting": total,
        "protected": protected,
        "unprotected": total - protected,
        "realtime_disabled": base.filter(AntivirusStatus.real_time_protection == False).count(),
        "outdated_definitions": base.filter(or_(AntivirusStatus.definition_date.is_(None),
                                                AntivirusStatus.definition_date < now - timedelta(days=def_days))).count(),
        "no_recent_scan": base.filter(SCAN_TRACKED, or_(AntivirusStatus.last_scan_date.is_(None),
                                          AntivirusStatus.last_scan_date < now - timedelta(days=scan_days))).count(),
        "threats_detected": int(base.with_entities(func.coalesce(func.sum(AntivirusStatus.threats_detected), 0)).scalar()),
        "by_product": dict(base.with_entities(func.coalesce(AntivirusStatus.product_name, "None"), func.count())
                           .group_by(AntivirusStatus.product_name).all()),
    }


def get_for_endpoint(db: Session, endpoint_id: int) -> AntivirusStatus:
    a = db.query(AntivirusStatus).filter(AntivirusStatus.endpoint_id == endpoint_id).first()
    if not a:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No antivirus data for this endpoint")
    return a


def request_scan(db: Session, endpoint_ids: List[int], scan_type: str, user: User) -> int:
    if scan_type not in ("quick", "full"):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "scan_type must be quick or full")
    return endpoint_service.queue_command(db, endpoint_ids, "av_scan", {"scan_type": scan_type}, user, expires_hours=24)


def request_definition_update(db: Session, endpoint_ids: List[int], user: User) -> int:
    return endpoint_service.queue_command(db, endpoint_ids, "av_update_definitions", {}, user, expires_hours=24)
