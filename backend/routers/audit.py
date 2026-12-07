from datetime import datetime
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from database import get_db
from dependencies import Pagination, require_permission
from models.audit import AuditLog
from models.user import User
from schemas.audit import AuditLogOut
from schemas.common import PaginatedResponse
from services import audit_service
from utils import export
from utils.helpers import paginate

router = APIRouter(prefix="/api/audit", tags=["audit"])
read = require_permission("audit", "read")


@router.get("", response_model=PaginatedResponse[AuditLogOut])
def list_logs(p: Pagination = Depends(), user_id: Optional[int] = None, action: Optional[str] = None,
              resource_type: Optional[str] = None, resource_id: Optional[str] = None, result: Optional[str] = None,
              search: Optional[str] = None, start: Optional[datetime] = None, end: Optional[datetime] = None,
              db: Session = Depends(get_db), _: User = Depends(read)):
    q = audit_service.query_logs(db, user_id, action, resource_type, resource_id, result, search, start, end)
    return paginate(q, p.page, p.page_size)


@router.get("/actions")
def distinct_actions(db: Session = Depends(get_db), _: User = Depends(read)):
    return sorted(a for (a,) in db.query(AuditLog.action).distinct())


@router.get("/export")
def export_logs(format: str = Query("csv", pattern="^(csv|excel|pdf)$"), user_id: Optional[int] = None,
                action: Optional[str] = None, resource_type: Optional[str] = None, result: Optional[str] = None,
                start: Optional[datetime] = None, end: Optional[datetime] = None,
                db: Session = Depends(get_db), user: User = Depends(read)):
    rows = audit_service.query_logs(db, user_id, action, resource_type, None, result, None, start, end).limit(50000).all()
    cols = ["timestamp", "username", "action", "resource_type", "resource_id", "result", "source_ip", "details"]
    data = [{c: getattr(r, c) for c in cols} for r in rows]
    content = export.render(format, cols, data, ["Time", "User", "Action", "Resource", "ID", "Result", "IP", "Details"],
                            title="Audit Log")
    audit_service.log_action(db, "audit.export", user, "audit_log", None, details=f"{len(rows)} rows, {format}")
    return export.file_response(content, format, "audit_log")


@router.get("/{log_id}", response_model=AuditLogOut)
def get_log(log_id: int, db: Session = Depends(get_db), _: User = Depends(read)):
    row = db.get(AuditLog, log_id)
    if not row:
        raise HTTPException(404, "Audit entry not found")
    return row
