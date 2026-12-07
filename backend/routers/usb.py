from datetime import datetime
from typing import List, Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from database import get_db
from dependencies import Pagination, require_permission
from models.user import User
from schemas.common import MessageResponse, PaginatedResponse
from schemas.policy import PolicyExceptionDecision
from schemas.usb import (USBAllowlistCreate, USBAllowlistOut, USBEventOut, USBExceptionRequest, USBOverview)
from services import report_service, usb_service
from utils import export
from utils.helpers import paginate

router = APIRouter(prefix="/api/usb", tags=["usb"])
read = require_permission("usb", "read")
write = require_permission("usb", "write")


@router.get("/overview", response_model=USBOverview)
def overview(db: Session = Depends(get_db), _: User = Depends(read)):
    return usb_service.overview(db)


@router.get("/events", response_model=PaginatedResponse[USBEventOut])
def events(p: Pagination = Depends(), endpoint_id: Optional[int] = None, action: Optional[str] = None,
           is_authorized: Optional[bool] = None, device_type: Optional[str] = None, search: Optional[str] = None,
           start: Optional[datetime] = None, end: Optional[datetime] = None,
           db: Session = Depends(get_db), _: User = Depends(read)):
    q = usb_service.list_events(db, endpoint_id, action, is_authorized, device_type, search, start, end)
    return paginate(q, p.page, p.page_size, usb_service.event_out)


@router.get("/events/export")
def export_events(format: str = Query("csv", pattern="^(csv|excel|pdf)$"), days: int = 30,
                  only_unauthorized: bool = False, db: Session = Depends(get_db), _: User = Depends(read)):
    content, _t = report_service.generate(db, "usb", format, {"days": days, "only_unauthorized": only_unauthorized})
    return export.file_response(content, format, "usb_events")


@router.get("/allowlist", response_model=List[USBAllowlistOut])
def allowlist(include_inactive: bool = False, search: Optional[str] = None, db: Session = Depends(get_db),
              _: User = Depends(read)):
    return usb_service.list_allowlist(db, include_inactive, search).all()


@router.post("/allowlist", response_model=USBAllowlistOut, status_code=201)
def add_allowlist(body: USBAllowlistCreate, db: Session = Depends(get_db), user: User = Depends(write)):
    return usb_service.add_allowlist(db, body, user)


@router.put("/allowlist/{entry_id}", response_model=USBAllowlistOut)
def update_allowlist(entry_id: int, body: USBAllowlistCreate, db: Session = Depends(get_db),
                     user: User = Depends(write)):
    return usb_service.update_allowlist(db, entry_id, body, user)


@router.delete("/allowlist/{entry_id}", response_model=MessageResponse)
def remove_allowlist(entry_id: int, db: Session = Depends(get_db), user: User = Depends(write)):
    usb_service.remove_allowlist(db, entry_id, user)
    return {"message": "Allowlist entry removed"}


@router.post("/exceptions", status_code=201)
def request_exception(body: USBExceptionRequest, db: Session = Depends(get_db), user: User = Depends(read)):
    return usb_service.request_exception(db, body, user)


@router.get("/exceptions", response_model=List[USBAllowlistOut])
def pending_exceptions(db: Session = Depends(get_db), _: User = Depends(read)):
    return usb_service.pending_exceptions(db).all()


@router.post("/exceptions/{entry_id}/decision", response_model=USBAllowlistOut)
def decide(entry_id: int, body: PolicyExceptionDecision, db: Session = Depends(get_db), user: User = Depends(write)):
    return usb_service.decide_exception(db, entry_id, body.approve, user)
