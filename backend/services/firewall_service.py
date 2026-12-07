from typing import List, Optional
from fastapi import HTTPException, status
from sqlalchemy import and_, or_
from sqlalchemy.orm import Session
from models.endpoint import Endpoint
from models.firewall import FirewallStatus
from models.user import User
from services import endpoint_service
from utils.helpers import model_to_dict

ALL_ON = and_(FirewallStatus.domain_profile_enabled == True, FirewallStatus.private_profile_enabled == True,
              FirewallStatus.public_profile_enabled == True)
ALL_OFF = and_(FirewallStatus.domain_profile_enabled == False, FirewallStatus.private_profile_enabled == False,
               FirewallStatus.public_profile_enabled == False)


def fw_out(f: FirewallStatus) -> dict:
    d = model_to_dict(f)
    d.update(checked_at=f.checked_at, computer_name=f.endpoint.computer_name if f.endpoint else None)
    return d


def _base(db: Session):
    return (db.query(FirewallStatus).join(Endpoint, Endpoint.id == FirewallStatus.endpoint_id)
            .filter(Endpoint.status != "decommissioned"))


def list_status(db: Session, state: Optional[str] = None, search: Optional[str] = None,
                is_compliant: Optional[bool] = None):
    q = _base(db)
    if state == "enabled":
        q = q.filter(ALL_ON)
    elif state == "disabled":
        q = q.filter(ALL_OFF)
    elif state == "partial":
        q = q.filter(~ALL_ON, ~ALL_OFF)
    if is_compliant is not None:
        q = q.filter(FirewallStatus.is_compliant == is_compliant)
    if search:
        q = q.filter(Endpoint.computer_name.like(f"%{search}%"))
    return q.order_by(FirewallStatus.is_compliant.asc(), Endpoint.computer_name)


def overview(db: Session) -> dict:
    base = _base(db)
    total = base.count()
    full = base.filter(ALL_ON).count()
    off = base.filter(ALL_OFF).count()
    compliant = base.filter(FirewallStatus.is_compliant == True).count()
    return {
        "total_reporting": total, "fully_enabled": full, "disabled": off, "partially_enabled": total - full - off,
        "compliant": compliant, "non_compliant": total - compliant,
        "profile_disabled_counts": {
            "domain": base.filter(FirewallStatus.domain_profile_enabled == False).count(),
            "private": base.filter(FirewallStatus.private_profile_enabled == False).count(),
            "public": base.filter(FirewallStatus.public_profile_enabled == False).count(),
        },
    }


def get_for_endpoint(db: Session, endpoint_id: int) -> FirewallStatus:
    f = db.query(FirewallStatus).filter(FirewallStatus.endpoint_id == endpoint_id).first()
    if not f:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No firewall data for this endpoint")
    return f


def request_enable(db: Session, endpoint_ids: List[int], user: User) -> int:
    return endpoint_service.queue_command(db, endpoint_ids, "firewall_enable",
                                          {"profiles": ["Domain", "Private", "Public"]}, user, expires_hours=24)
