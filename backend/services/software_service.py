from typing import Optional
from fastapi import HTTPException, status
from sqlalchemy import func, or_
from sqlalchemy.orm import Session
from models.endpoint import Endpoint
from models.software import SoftwareInventory, SoftwareList
from models.user import User
from schemas.software import SoftwareListCreate
from services import alert_service, audit_service
from utils.helpers import model_to_dict


def _matches(entry: SoftwareList, name: str, publisher: Optional[str]) -> bool:
    """Blocklist names are case-insensitive substring matches; publisher, if set, must match too."""
    if entry.name.lower() not in (name or "").lower():
        return False
    if entry.publisher and entry.publisher.lower() not in (publisher or "").lower():
        return False
    return True


def _blocklist(db: Session):
    return db.query(SoftwareList).filter(SoftwareList.list_type == "block", SoftwareList.is_active == True).all()


def evaluate_blocklist(db: Session, ep: Endpoint) -> int:
    blocked = _blocklist(db)
    installed = db.query(SoftwareInventory).filter(SoftwareInventory.endpoint_id == ep.id).all()
    hits = [(s, b) for s in installed for b in blocked if _matches(b, s.name, s.publisher)]
    if hits:
        names = sorted({s.name for s, _ in hits})
        alert_service.raise_alert(db, "blocked_software", "high", f"Blocked software on {ep.computer_name}",
                                  "Installed: " + ", ".join(names[:20]), ep.id)
    else:
        alert_service.auto_resolve(db, "blocked_software", ep.id)
    return len(hits)


def list_inventory(db: Session, endpoint_id: Optional[int] = None, search: Optional[str] = None,
                   publisher: Optional[str] = None, include_system: bool = False):
    q = db.query(SoftwareInventory)
    if endpoint_id:
        q = q.filter(SoftwareInventory.endpoint_id == endpoint_id)
    if not include_system:
        q = q.filter(SoftwareInventory.is_system_component == False)
    if search:
        q = q.filter(SoftwareInventory.name.like(f"%{search}%"))
    if publisher:
        q = q.filter(SoftwareInventory.publisher.like(f"%{publisher}%"))
    return q.order_by(SoftwareInventory.name)


def software_out(s: SoftwareInventory) -> dict:
    d = model_to_dict(s)
    d["install_date"] = s.install_date
    d["detected_at"] = s.detected_at
    d["computer_name"] = s.endpoint.computer_name if s.endpoint else None
    return d


def aggregate(db: Session, search: Optional[str] = None, limit: int = 200, offset: int = 0) -> dict:
    q = (db.query(SoftwareInventory.name, SoftwareInventory.publisher,
                  func.count(func.distinct(SoftwareInventory.endpoint_id)).label("cnt"))
         .filter(SoftwareInventory.is_system_component == False))
    if search:
        q = q.filter(SoftwareInventory.name.like(f"%{search}%"))
    q = q.group_by(SoftwareInventory.name, SoftwareInventory.publisher)
    total = q.count()
    rows = q.order_by(func.count(func.distinct(SoftwareInventory.endpoint_id)).desc()).offset(offset).limit(limit).all()
    lists = db.query(SoftwareList).filter(SoftwareList.is_active == True).all()
    items = []
    for name, publisher, cnt in rows:
        versions = [v for (v,) in db.query(SoftwareInventory.version).filter(
            SoftwareInventory.name == name).distinct().limit(10)]
        status_ = next((l.list_type for l in lists if _matches(l, name, publisher)), None)
        items.append({"name": name, "publisher": publisher, "install_count": cnt,
                      "versions": versions, "list_status": status_})
    return {"items": items, "total": total}


def overview(db: Session) -> dict:
    base = db.query(SoftwareInventory).filter(SoftwareInventory.is_system_component == False)
    blocked = _blocklist(db)
    blocked_installs = 0
    endpoints_with_blocked = set()
    if blocked:
        conds = [SoftwareInventory.name.like(f"%{b.name}%") for b in blocked]
        for s in base.filter(or_(*conds)).all():
            if any(_matches(b, s.name, s.publisher) for b in blocked):
                blocked_installs += 1
                endpoints_with_blocked.add(s.endpoint_id)
    top = (base.with_entities(SoftwareInventory.name, func.count(func.distinct(SoftwareInventory.endpoint_id)))
           .group_by(SoftwareInventory.name).order_by(func.count(func.distinct(SoftwareInventory.endpoint_id)).desc())
           .limit(10).all())
    return {
        "unique_titles": base.with_entities(func.count(func.distinct(SoftwareInventory.name))).scalar() or 0,
        "total_installs": base.count(),
        "blocked_installs": blocked_installs,
        "endpoints_with_blocked": len(endpoints_with_blocked),
        "top_titles": [{"name": n, "install_count": c} for n, c in top],
    }


def endpoints_with_title(db: Session, name: str):
    return (db.query(Endpoint.id, Endpoint.computer_name, SoftwareInventory.version, SoftwareInventory.install_date)
            .join(SoftwareInventory, SoftwareInventory.endpoint_id == Endpoint.id)
            .filter(SoftwareInventory.name == name).order_by(Endpoint.computer_name).all())


def list_entries(db: Session, list_type: Optional[str] = None):
    q = db.query(SoftwareList).filter(SoftwareList.is_active == True)
    if list_type:
        q = q.filter(SoftwareList.list_type == list_type)
    entries = q.order_by(SoftwareList.name).all()
    out = []
    for e in entries:
        d = model_to_dict(e)
        d["created_at"] = e.created_at
        if e.list_type == "block":
            candidates = db.query(SoftwareInventory).filter(SoftwareInventory.name.like(f"%{e.name}%")).all()
            d["violation_count"] = len({s.endpoint_id for s in candidates if _matches(e, s.name, s.publisher)})
        else:
            d["violation_count"] = 0
        out.append(d)
    return out


def add_entry(db: Session, data: SoftwareListCreate, user: User) -> SoftwareList:
    entry = SoftwareList(**data.model_dump(), added_by=user.id)
    db.add(entry)
    db.flush()
    audit_service.log_action(db, f"software.{data.list_type}list.add", user, "software_list", entry.id,
                             new_value=data.model_dump())
    db.refresh(entry)
    return entry


def remove_entry(db: Session, entry_id: int, user: User) -> None:
    entry = db.get(SoftwareList, entry_id)
    if not entry:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Entry not found")
    entry.is_active = False
    audit_service.log_action(db, f"software.{entry.list_type}list.remove", user, "software_list", entry.id)
