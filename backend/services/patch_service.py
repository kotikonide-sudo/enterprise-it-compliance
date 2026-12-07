from typing import List, Optional
from fastapi import HTTPException, status
from sqlalchemy import func, case
from sqlalchemy.orm import Session
from models.endpoint import Endpoint
from models.group import EndpointGroupMember
from models.patch import EndpointPatch, PatchInventory
from models.user import User
from schemas.patch import PatchCreate, PatchDeployRequest
from services import audit_service, endpoint_service
from utils.helpers import model_to_dict, to_float


def _counts_subquery(db: Session):
    def cnt(s):
        return func.sum(case((EndpointPatch.status == s, 1), else_=0))
    return (db.query(EndpointPatch.patch_id.label("pid"), cnt("missing").label("missing"),
                     cnt("installed").label("installed"), cnt("failed").label("failed"))
            .group_by(EndpointPatch.patch_id).subquery())


def list_patches(db: Session, severity: Optional[str] = None, search: Optional[str] = None,
                 only_missing: bool = False, include_superseded: bool = False):
    sub = _counts_subquery(db)
    q = (db.query(PatchInventory, func.coalesce(sub.c.missing, 0), func.coalesce(sub.c.installed, 0),
                  func.coalesce(sub.c.failed, 0))
         .outerjoin(sub, sub.c.pid == PatchInventory.id))
    if severity:
        q = q.filter(PatchInventory.severity.in_(severity.split(",")))
    if not include_superseded:
        q = q.filter(PatchInventory.is_superseded == False)
    if only_missing:
        q = q.filter(func.coalesce(sub.c.missing, 0) + func.coalesce(sub.c.failed, 0) > 0)
    if search:
        like = f"%{search}%"
        q = q.filter((PatchInventory.title.like(like)) | (PatchInventory.kb_article.like(like)) |
                     (PatchInventory.patch_id.like(like)))
    order = case({"critical": 0, "high": 1, "medium": 2, "low": 3}, value=PatchInventory.severity)
    return q.order_by(order, PatchInventory.release_date.desc())


def patch_row_out(row) -> dict:
    p, missing, installed, failed = row
    d = model_to_dict(p)
    d.update(release_date=p.release_date, created_at=p.created_at, missing_count=int(missing),
             installed_count=int(installed), failed_count=int(failed))
    return d


def get_patch(db: Session, pid: int) -> PatchInventory:
    p = db.get(PatchInventory, pid)
    if not p:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Patch not found")
    return p


def create_patch(db: Session, data: PatchCreate, user: User) -> PatchInventory:
    if db.query(PatchInventory).filter(PatchInventory.patch_id == data.patch_id).first():
        raise HTTPException(status.HTTP_409_CONFLICT, "Patch already exists")
    p = PatchInventory(**data.model_dump())
    db.add(p)
    db.flush()
    audit_service.log_action(db, "patch.create", user, "patch", p.id, new_value=data.model_dump(mode="json"))
    db.refresh(p)
    return p


def update_patch(db: Session, p: PatchInventory, data: PatchCreate, user: User) -> PatchInventory:
    before = model_to_dict(p)
    for k, v in data.model_dump().items():
        setattr(p, k, v)
    audit_service.log_action(db, "patch.update", user, "patch", p.id, before, model_to_dict(p))
    db.refresh(p)
    return p


def endpoint_patch_out(ep_patch: EndpointPatch) -> dict:
    return {"id": ep_patch.id, "endpoint_id": ep_patch.endpoint_id,
            "computer_name": ep_patch.endpoint.computer_name if ep_patch.endpoint else None,
            "patch_id": ep_patch.patch_id, "patch_identifier": ep_patch.patch.patch_id if ep_patch.patch else None,
            "title": ep_patch.patch.title if ep_patch.patch else None,
            "severity": ep_patch.patch.severity if ep_patch.patch else None, "status": ep_patch.status,
            "installed_date": ep_patch.installed_date, "failure_reason": ep_patch.failure_reason,
            "detected_at": ep_patch.detected_at}


def patch_endpoints(db: Session, patch_pk: int, status_: Optional[str] = None):
    q = db.query(EndpointPatch).filter(EndpointPatch.patch_id == patch_pk)
    if status_:
        q = q.filter(EndpointPatch.status.in_(status_.split(",")))
    return q.order_by(EndpointPatch.status)


def endpoint_patches(db: Session, endpoint_id: int, status_: Optional[str] = None):
    q = db.query(EndpointPatch).filter(EndpointPatch.endpoint_id == endpoint_id)
    if status_:
        q = q.filter(EndpointPatch.status.in_(status_.split(",")))
    return q.order_by(EndpointPatch.status, EndpointPatch.detected_at.desc())


def overview(db: Session) -> dict:
    missing = (db.query(PatchInventory.severity, func.count(EndpointPatch.id))
               .join(EndpointPatch, EndpointPatch.patch_id == PatchInventory.id)
               .filter(EndpointPatch.status.in_(["missing", "failed"]), PatchInventory.is_superseded == False)
               .group_by(PatchInventory.severity).all())
    by_sev = dict(missing)
    vulnerable = (db.query(func.count(func.distinct(EndpointPatch.endpoint_id)))
                  .join(Endpoint, Endpoint.id == EndpointPatch.endpoint_id)
                  .filter(EndpointPatch.status.in_(["missing", "failed"]), Endpoint.status != "decommissioned").scalar() or 0)
    reporting = (db.query(func.count(func.distinct(EndpointPatch.endpoint_id)))
                 .join(Endpoint, Endpoint.id == EndpointPatch.endpoint_id)
                 .filter(Endpoint.status != "decommissioned").scalar() or 0)
    return {
        "total_patches": db.query(PatchInventory).filter(PatchInventory.is_superseded == False).count(),
        "critical_missing": by_sev.get("critical", 0),
        "high_missing": by_sev.get("high", 0),
        "vulnerable_endpoints": vulnerable,
        "fully_patched_endpoints": reporting - vulnerable,
        "failed_installs": db.query(EndpointPatch).filter(EndpointPatch.status == "failed").count(),
        "by_severity": by_sev,
    }


def vulnerable_endpoints(db: Session, limit: int = 100) -> List[dict]:
    def cnt(sev):
        return func.sum(case((PatchInventory.severity == sev, 1), else_=0))
    rows = (db.query(Endpoint.id, Endpoint.computer_name, Endpoint.compliance_score, cnt("critical"), cnt("high"),
                     func.count(EndpointPatch.id))
            .join(EndpointPatch, EndpointPatch.endpoint_id == Endpoint.id)
            .join(PatchInventory, PatchInventory.id == EndpointPatch.patch_id)
            .filter(EndpointPatch.status.in_(["missing", "failed"]), Endpoint.status != "decommissioned",
                    PatchInventory.is_superseded == False)
            .group_by(Endpoint.id, Endpoint.computer_name, Endpoint.compliance_score)
            .order_by(cnt("critical").desc(), cnt("high").desc(), func.count(EndpointPatch.id).desc())
            .limit(limit).all())
    return [{"endpoint_id": i, "computer_name": n, "compliance_score": to_float(s), "missing_critical": int(c or 0),
             "missing_high": int(h or 0), "missing_total": t} for i, n, s, c, h, t in rows]


def deploy(db: Session, req: PatchDeployRequest, user: User) -> dict:
    patches = db.query(PatchInventory).filter(PatchInventory.id.in_(req.patch_ids)).all()
    if not patches:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No matching patches")
    targets = set(req.endpoint_ids or [])
    if req.group_id is not None:
        targets |= {e for (e,) in db.query(EndpointGroupMember.endpoint_id).filter(EndpointGroupMember.group_id == req.group_id)}
    # Only send to endpoints that actually need at least one of these patches
    needing = {e for (e,) in db.query(EndpointPatch.endpoint_id).filter(
        EndpointPatch.patch_id.in_([p.id for p in patches]), EndpointPatch.endpoint_id.in_(targets or [-1]),
        EndpointPatch.status.in_(["missing", "failed"]))}
    if not needing:
        return {"queued": 0, "endpoint_ids": [], "message": "No targeted endpoint is missing these patches"}
    kbs = [p.kb_article or p.patch_id for p in patches]
    n = endpoint_service.queue_command(db, sorted(needing), "install_patches",
                                       {"kb_articles": kbs, "allow_reboot": req.allow_reboot}, user)
    db.query(EndpointPatch).filter(EndpointPatch.endpoint_id.in_(needing),
                                   EndpointPatch.patch_id.in_([p.id for p in patches]),
                                   EndpointPatch.status.in_(["missing", "failed"])) \
        .update({EndpointPatch.status: "pending"}, synchronize_session=False)
    db.commit()
    return {"queued": n, "endpoint_ids": sorted(needing)}
