from typing import List, Optional
from fastapi import HTTPException, status
from sqlalchemy import func, case
from sqlalchemy.orm import Session
from models.endpoint import Endpoint
from models.group import EndpointGroupMember
from models.settings import MaintenanceWindow
from models.update import UpdateInventory
from models.user import User
from schemas.update import MaintenanceWindowCreate, UpdateDeployRequest
from services import audit_service, endpoint_service
from utils.helpers import model_to_dict


def update_out(u: UpdateInventory) -> dict:
    d = model_to_dict(u)
    d.update(install_date=u.install_date, detected_at=u.detected_at, updated_at=u.updated_at,
             computer_name=u.endpoint.computer_name if u.endpoint else None)
    return d


def list_updates(db: Session, endpoint_id: Optional[int] = None, status_: Optional[str] = None,
                 classification: Optional[str] = None, severity: Optional[str] = None, search: Optional[str] = None):
    q = db.query(UpdateInventory)
    if endpoint_id:
        q = q.filter(UpdateInventory.endpoint_id == endpoint_id)
    if status_:
        q = q.filter(UpdateInventory.status.in_(status_.split(",")))
    if classification:
        q = q.filter(UpdateInventory.classification.in_(classification.split(",")))
    if severity:
        q = q.filter(UpdateInventory.severity.in_(severity.split(",")))
    if search:
        like = f"%{search}%"
        q = q.filter((UpdateInventory.title.like(like)) | (UpdateInventory.kb_article.like(like)))
    return q.order_by(UpdateInventory.detected_at.desc())


def aggregate(db: Session, status_: Optional[str] = None, classification: Optional[str] = None,
              search: Optional[str] = None) -> List[dict]:
    """One row per update across the fleet, with per-status endpoint counts."""
    def count_of(s):
        return func.sum(case((UpdateInventory.status == s, 1), else_=0))
    q = db.query(UpdateInventory.update_id, func.max(UpdateInventory.kb_article), func.max(UpdateInventory.title),
                 func.max(UpdateInventory.classification), func.max(UpdateInventory.severity),
                 count_of("installed"), count_of("pending"), count_of("failed"), count_of("awaiting_reboot"))
    if classification:
        q = q.filter(UpdateInventory.classification.in_(classification.split(",")))
    if search:
        like = f"%{search}%"
        q = q.filter((UpdateInventory.title.like(like)) | (UpdateInventory.kb_article.like(like)))
    rows = q.group_by(UpdateInventory.update_id).all()
    out = [{"update_id": r[0], "kb_article": r[1], "title": r[2], "classification": r[3], "severity": r[4],
            "installed": int(r[5] or 0), "pending": int(r[6] or 0), "failed": int(r[7] or 0),
            "awaiting_reboot": int(r[8] or 0)} for r in rows]
    if status_:
        out = [r for r in out if any(r.get(s, 0) for s in status_.split(","))]
    return sorted(out, key=lambda r: (-(r["pending"] + r["failed"]), r["title"] or ""))


def overview(db: Session) -> dict:
    total = db.query(Endpoint).filter(Endpoint.status != "decommissioned").count()
    outstanding = ["pending", "failed", "awaiting_reboot", "downloading"]
    with_outstanding = (db.query(func.count(func.distinct(UpdateInventory.endpoint_id)))
                        .join(Endpoint, Endpoint.id == UpdateInventory.endpoint_id)
                        .filter(UpdateInventory.status.in_(outstanding), Endpoint.status != "decommissioned").scalar())
    by_status = dict(db.query(UpdateInventory.status, func.count()).group_by(UpdateInventory.status).all())
    open_q = db.query(UpdateInventory).filter(UpdateInventory.status.in_(outstanding))
    return {
        "total_endpoints": total,
        "fully_updated": total - (with_outstanding or 0),
        "pending_updates": by_status.get("pending", 0) + by_status.get("downloading", 0),
        "failed_updates": by_status.get("failed", 0),
        "awaiting_reboot": (db.query(func.count(func.distinct(UpdateInventory.endpoint_id)))
                            .filter(UpdateInventory.status == "awaiting_reboot").scalar() or 0),
        "by_classification": dict(open_q.with_entities(UpdateInventory.classification, func.count())
                                  .group_by(UpdateInventory.classification).all()),
        "by_severity": dict(open_q.with_entities(UpdateInventory.severity, func.count())
                            .group_by(UpdateInventory.severity).all()),
    }


def _resolve_targets(db: Session, endpoint_ids: Optional[List[int]], group_id: Optional[int]) -> List[int]:
    ids = set(endpoint_ids or [])
    if group_id is not None:
        ids |= {eid for (eid,) in db.query(EndpointGroupMember.endpoint_id).filter(EndpointGroupMember.group_id == group_id)}
    return sorted(ids)


def deploy(db: Session, req: UpdateDeployRequest, user: User) -> dict:
    targets = _resolve_targets(db, req.endpoint_ids, req.group_id)
    if not targets:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "No target endpoints")
    n = endpoint_service.queue_command(db, targets, "install_updates",
                                       {"update_ids": req.update_ids, "allow_reboot": req.allow_reboot,
                                        "respect_maintenance_window": req.respect_maintenance_window}, user)
    return {"queued": n, "endpoint_ids": targets}


def scan(db: Session, endpoint_ids: List[int], user: User) -> int:
    return endpoint_service.queue_command(db, endpoint_ids, "scan_updates", {}, user)


# ---------- Maintenance windows ----------

def list_windows(db: Session):
    return db.query(MaintenanceWindow).order_by(MaintenanceWindow.name).all()


def create_window(db: Session, data: MaintenanceWindowCreate, user: User) -> MaintenanceWindow:
    if data.end_time == data.start_time:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Start and end time must differ")
    w = MaintenanceWindow(**data.model_dump())
    db.add(w)
    db.flush()
    audit_service.log_action(db, "maintenance_window.create", user, "maintenance_window", w.id,
                             new_value=model_to_dict(w))
    db.refresh(w)
    return w


def update_window(db: Session, window_id: int, data: MaintenanceWindowCreate, user: User) -> MaintenanceWindow:
    w = db.get(MaintenanceWindow, window_id)
    if not w:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Maintenance window not found")
    before = model_to_dict(w)
    for k, v in data.model_dump().items():
        setattr(w, k, v)
    audit_service.log_action(db, "maintenance_window.update", user, "maintenance_window", w.id, before, model_to_dict(w))
    db.refresh(w)
    return w


def delete_window(db: Session, window_id: int, user: User) -> None:
    w = db.get(MaintenanceWindow, window_id)
    if not w:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Maintenance window not found")
    before = model_to_dict(w)
    db.delete(w)
    audit_service.log_action(db, "maintenance_window.delete", user, "maintenance_window", window_id, previous_value=before)


def windows_for_endpoint(db: Session, endpoint_id: int) -> List[dict]:
    group_ids = [g for (g,) in db.query(EndpointGroupMember.group_id).filter(EndpointGroupMember.endpoint_id == endpoint_id)]
    q = db.query(MaintenanceWindow).filter(MaintenanceWindow.is_enabled == True)
    rows = q.filter((MaintenanceWindow.target_group_id.is_(None)) | (MaintenanceWindow.target_group_id.in_(group_ids or [-1])))
    return [{"day_of_week": w.day_of_week, "start_time": w.start_time.strftime("%H:%M"),
             "end_time": w.end_time.strftime("%H:%M"), "allow_reboot": w.allow_reboot} for w in rows]
