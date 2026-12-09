from typing import List, Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from database import get_db
from dependencies import Pagination, require_permission
from models.user import User
from schemas.alert import (AlertCreate, AlertDetailOut, AlertNoteCreate, AlertNoteOut, AlertOut, AlertOverview,
                           AlertResolve, AlertUpdate, BulkAlertAction, EscalationRule)
from schemas.common import MessageResponse, PaginatedResponse
from services import alert_service, audit_service, settings_service
from utils import export
from utils.helpers import paginate

router = APIRouter(prefix="/api/alerts", tags=["alerts"])
read = require_permission("alerts", "read")
write = require_permission("alerts", "write")


@router.get("/overview", response_model=AlertOverview)
def overview(db: Session = Depends(get_db), _: User = Depends(read)):
    return alert_service.overview(db)


@router.get("", response_model=PaginatedResponse[AlertOut])
def list_alerts(p: Pagination = Depends(), status: Optional[str] = None, severity: Optional[str] = None,
                alert_type: Optional[str] = None, endpoint_id: Optional[int] = None,
                assigned_to: Optional[int] = None, search: Optional[str] = None, include_muted: bool = True,
                active_only: bool = False, db: Session = Depends(get_db), _: User = Depends(read)):
    q = alert_service.list_alerts(db, status, severity, alert_type, endpoint_id, assigned_to, search,
                                  include_muted, active_only)
    return paginate(q, p.page, p.page_size, alert_service.alert_out)


@router.get("/export")
def export_alerts(format: str = Query("csv", pattern=export.FORMAT), status: Optional[str] = None,
                  severity: Optional[str] = None, alert_type: Optional[str] = None,
                  endpoint_id: Optional[int] = None, assigned_to: Optional[int] = None,
                  search: Optional[str] = None, include_muted: bool = True, active_only: bool = False,
                  db: Session = Depends(get_db), _: User = Depends(read)):
    q = alert_service.list_alerts(db, status, severity, alert_type, endpoint_id, assigned_to, search,
                                  include_muted, active_only)
    return export.export_query(
        format, q, alert_service.alert_out,
        ["created_at", "severity", "status", "alert_type", "computer_name", "title", "description",
         "assignee_name", "acknowledged_at", "resolved_at", "resolution_notes", "is_muted"],
        ["Created", "Severity", "Status", "Type", "Computer", "Title", "Description", "Assigned to",
         "Acknowledged", "Resolved", "Resolution notes", "Muted"],
        "Alerts", "alerts")


@router.post("", response_model=AlertOut, status_code=201)
def create_incident(body: AlertCreate, db: Session = Depends(get_db), user: User = Depends(write)):
    return alert_service.alert_out(alert_service.create_manual(db, body, user))


@router.post("/bulk", response_model=MessageResponse)
def bulk(body: BulkAlertAction, db: Session = Depends(get_db), user: User = Depends(write)):
    n = alert_service.bulk_action(db, body.ids, body.action, user, body.resolution_notes)
    return {"message": f"{body.action.title()} applied to {n} alert(s)"}


@router.get("/escalation-rules", response_model=List[EscalationRule])
def get_rules(db: Session = Depends(get_db), _: User = Depends(read)):
    return settings_service.get_setting(db, "escalation_rules") or []


@router.put("/escalation-rules", response_model=List[EscalationRule])
def set_rules(body: List[EscalationRule], db: Session = Depends(get_db), user: User = Depends(write)):
    before = settings_service.get_setting(db, "escalation_rules")
    value = [r.model_dump() for r in body]
    settings_service.set_setting(db, "escalation_rules", value, user.id, "notifications")
    audit_service.log_action(db, "alerts.escalation_rules.update", user, "system_setting", "escalation_rules",
                             before, value)
    return value


@router.get("/{alert_id}", response_model=AlertDetailOut)
def get_alert(alert_id: int, db: Session = Depends(get_db), _: User = Depends(read)):
    return alert_service.alert_detail_out(alert_service.get_alert(db, alert_id))


@router.patch("/{alert_id}", response_model=AlertDetailOut)
def update_alert(alert_id: int, body: AlertUpdate, db: Session = Depends(get_db), user: User = Depends(write)):
    a = alert_service.update_alert(db, alert_service.get_alert(db, alert_id), body, user)
    return alert_service.alert_detail_out(a)


@router.post("/{alert_id}/acknowledge", response_model=AlertDetailOut)
def acknowledge(alert_id: int, db: Session = Depends(get_db), user: User = Depends(write)):
    a = alert_service.update_alert(db, alert_service.get_alert(db, alert_id), AlertUpdate(status="acknowledged"), user)
    return alert_service.alert_detail_out(a)


@router.post("/{alert_id}/resolve", response_model=AlertDetailOut)
def resolve(alert_id: int, body: AlertResolve, db: Session = Depends(get_db), user: User = Depends(write)):
    a = alert_service.update_alert(db, alert_service.get_alert(db, alert_id),
                                   AlertUpdate(status="resolved", resolution_notes=body.resolution_notes), user)
    return alert_service.alert_detail_out(a)


@router.post("/{alert_id}/notes", response_model=AlertNoteOut, status_code=201)
def add_note(alert_id: int, body: AlertNoteCreate, db: Session = Depends(get_db), user: User = Depends(write)):
    n = alert_service.add_note(db, alert_service.get_alert(db, alert_id), body.note, user)
    return {"id": n.id, "alert_id": n.alert_id, "user_id": n.user_id, "username": user.username,
            "note": n.note, "created_at": n.created_at}
