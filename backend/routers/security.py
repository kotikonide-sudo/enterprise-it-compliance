from typing import List, Optional
from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from database import get_db
from dependencies import Pagination, require_permission
from models.user import User
from schemas.common import MessageResponse, PaginatedResponse
from schemas.security import DeviceSecurityOut, SecurityOverview
from services import security_service
from utils import export
from utils.helpers import paginate

router = APIRouter(prefix="/api/security", tags=["security"])
read = require_permission("security", "read")
write = require_permission("security", "write")


class BitLockerBody(BaseModel):
    endpoint_ids: List[int] = Field(..., min_length=1)
    action: str = "enable"


@router.get("/overview", response_model=SecurityOverview)
def overview(db: Session = Depends(get_db), _: User = Depends(read)):
    return security_service.overview(db)


@router.get("", response_model=PaginatedResponse[DeviceSecurityOut])
def list_status(p: Pagination = Depends(), bitlocker_status: Optional[str] = None, issue: Optional[str] = None,
                search: Optional[str] = None, is_compliant: Optional[bool] = None,
                db: Session = Depends(get_db), _: User = Depends(read)):
    q = security_service.list_status(db, bitlocker_status, issue, search, is_compliant)
    return paginate(q, p.page, p.page_size, security_service.sec_out)


@router.get("/export")
def export_status(format: str = Query("csv", pattern=export.FORMAT), bitlocker_status: Optional[str] = None,
                  issue: Optional[str] = None, search: Optional[str] = None, is_compliant: Optional[bool] = None,
                  db: Session = Depends(get_db), _: User = Depends(read)):
    return export.export_query(
        format, security_service.list_status(db, bitlocker_status, issue, search, is_compliant),
        security_service.sec_out,
        ["computer_name", "bitlocker_status", "bitlocker_percentage", "encryption_method", "tpm_present",
         "tpm_version", "tpm_enabled", "secure_boot_enabled", "uefi_enabled", "local_admin_accounts",
         "laps_configured", "laps_password_expiry", "screen_lock_timeout", "is_compliant", "checked_at"],
        ["Computer", "BitLocker", "Encrypted %", "Encryption method", "TPM present", "TPM version", "TPM enabled",
         "Secure Boot", "UEFI", "Local admins", "LAPS", "LAPS password expiry", "Screen lock (s)", "Compliant",
         "Checked"],
        "Device security", "device_security")


@router.get("/endpoint/{endpoint_id}", response_model=DeviceSecurityOut)
def endpoint_status(endpoint_id: int, db: Session = Depends(get_db), _: User = Depends(read)):
    return security_service.sec_out(security_service.get_for_endpoint(db, endpoint_id))


@router.post("/bitlocker", response_model=MessageResponse)
def bitlocker(body: BitLockerBody, db: Session = Depends(get_db), user: User = Depends(write)):
    n = security_service.request_bitlocker(db, body.endpoint_ids, body.action, user)
    return {"message": f"BitLocker {body.action} queued on {n} endpoint(s)"}
