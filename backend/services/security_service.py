from typing import List, Optional
from fastapi import HTTPException, status
from sqlalchemy import func, or_
from sqlalchemy.orm import Session
from models.endpoint import Endpoint
from models.security import DeviceSecurity
from models.user import User
from services import endpoint_service, settings_service
from utils.helpers import model_to_dict


def sec_out(s: DeviceSecurity) -> dict:
    d = model_to_dict(s)
    d.update(checked_at=s.checked_at, laps_password_expiry=s.laps_password_expiry,
             local_admin_accounts=s.local_admin_accounts or [],
             computer_name=s.endpoint.computer_name if s.endpoint else None)
    return d


def _base(db: Session):
    return (db.query(DeviceSecurity).join(Endpoint, Endpoint.id == DeviceSecurity.endpoint_id)
            .filter(Endpoint.status != "decommissioned"))


def list_status(db: Session, bitlocker_status: Optional[str] = None, issue: Optional[str] = None,
                search: Optional[str] = None, is_compliant: Optional[bool] = None):
    q = _base(db)
    if bitlocker_status:
        q = q.filter(DeviceSecurity.bitlocker_status.in_(bitlocker_status.split(",")))
    if issue == "no_tpm":
        q = q.filter(or_(DeviceSecurity.tpm_present == False, DeviceSecurity.tpm_enabled == False))
    elif issue == "no_secure_boot":
        q = q.filter(DeviceSecurity.secure_boot_enabled == False)
    elif issue == "no_laps":
        q = q.filter(DeviceSecurity.laps_configured == False)
    elif issue == "screen_lock":
        limit = settings_service.get_int(db, "screen_lock_max_seconds")
        q = q.filter(or_(DeviceSecurity.screen_lock_timeout == 0, DeviceSecurity.screen_lock_timeout > limit))
    if is_compliant is not None:
        q = q.filter(DeviceSecurity.is_compliant == is_compliant)
    if search:
        q = q.filter(Endpoint.computer_name.like(f"%{search}%"))
    rows = q.order_by(DeviceSecurity.is_compliant.asc(), Endpoint.computer_name)
    return rows


def overview(db: Session) -> dict:
    base = _base(db)
    by_status = dict(base.with_entities(DeviceSecurity.bitlocker_status, func.count())
                     .group_by(DeviceSecurity.bitlocker_status).all())
    max_admins = settings_service.get_int(db, "max_local_admins")
    lock_limit = settings_service.get_int(db, "screen_lock_max_seconds")
    # JSON length isn't portable across MySQL/SQLite, so count admins in Python
    excessive = sum(1 for (admins,) in base.with_entities(DeviceSecurity.local_admin_accounts)
                    if len(admins or []) > max_admins)
    return {
        "total_reporting": base.count(),
        "encrypted": by_status.get("encrypted", 0),
        "encrypting": by_status.get("encrypting", 0),
        "not_encrypted": by_status.get("decrypted", 0) + by_status.get("unknown", 0),
        "suspended": by_status.get("suspended", 0),
        "tpm_ready": base.filter(DeviceSecurity.tpm_present == True, DeviceSecurity.tpm_enabled == True).count(),
        "secure_boot": base.filter(DeviceSecurity.secure_boot_enabled == True).count(),
        "laps_configured": base.filter(DeviceSecurity.laps_configured == True).count(),
        "excessive_admins": excessive,
        "screen_lock_compliant": base.filter(DeviceSecurity.screen_lock_timeout > 0,
                                             DeviceSecurity.screen_lock_timeout <= lock_limit).count(),
    }


def get_for_endpoint(db: Session, endpoint_id: int) -> DeviceSecurity:
    s = db.query(DeviceSecurity).filter(DeviceSecurity.endpoint_id == endpoint_id).first()
    if not s:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No device security data for this endpoint")
    return s


def request_bitlocker(db: Session, endpoint_ids: List[int], action: str, user: User) -> int:
    if action not in ("enable", "resume"):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "action must be enable or resume")
    return endpoint_service.queue_command(db, endpoint_ids, f"bitlocker_{action}",
                                          {"encryption_method": "XtsAes256"}, user)
