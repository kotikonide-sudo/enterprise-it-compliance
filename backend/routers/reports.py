import json
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from database import get_db
from dependencies import require_permission
from models.settings import ScheduledReport
from models.user import User
from schemas.common import MessageResponse
from schemas.settings import ScheduledReportCreate, ScheduledReportOut
from services import audit_service, report_service
from utils import export

router = APIRouter(prefix="/api/reports", tags=["reports"])
read = require_permission("reports", "read")
write = require_permission("reports", "write")

REPORT_CATALOG = [
    {"type": "compliance", "name": "Compliance Report", "description": "Per-endpoint score and category breakdown"},
    {"type": "security", "name": "Security Posture", "description": "Antivirus, firewall, BitLocker, TPM, admins"},
    {"type": "patches", "name": "Missing Patches", "description": "Outstanding patches per endpoint with CVEs"},
    {"type": "usb", "name": "USB Activity", "description": "Device connections, blocks and unauthorized use"},
    {"type": "software", "name": "Software Inventory", "description": "Installed applications across the fleet"},
    {"type": "alerts", "name": "Alerts", "description": "Alerts raised over a period with resolution status"},
    {"type": "endpoints", "name": "Endpoint Inventory", "description": "Hardware, OS and agent details"},
]


def _params(params: Optional[str]) -> dict:
    if not params:
        return {}
    try:
        val = json.loads(params)
        if not isinstance(val, dict):
            raise ValueError
        return val
    except ValueError:
        raise HTTPException(422, "params must be a JSON object")


@router.get("/types")
def report_types(_: User = Depends(read)):
    return REPORT_CATALOG


@router.get("/preview/{report_type}")
def preview(report_type: str, params: Optional[str] = None, limit: int = Query(100, le=1000),
            db: Session = Depends(get_db), _: User = Depends(read)):
    return report_service.preview(db, report_type, _params(params), limit)


@router.get("/generate/{report_type}")
def generate(report_type: str, format: str = Query("pdf", pattern="^(csv|excel|pdf)$"),
             params: Optional[str] = None, db: Session = Depends(get_db), user: User = Depends(read)):
    content, _title = report_service.generate(db, report_type, format, _params(params))
    audit_service.log_action(db, "report.generate", user, "report", report_type, details=f"format={format}")
    return export.file_response(content, format, f"{report_type}_report")


@router.get("/scheduled", response_model=List[ScheduledReportOut])
def list_scheduled(db: Session = Depends(get_db), _: User = Depends(read)):
    return db.query(ScheduledReport).order_by(ScheduledReport.name).all()


@router.post("/scheduled", response_model=ScheduledReportOut, status_code=201)
def create_scheduled(body: ScheduledReportCreate, db: Session = Depends(get_db), user: User = Depends(write)):
    return report_service.create_scheduled(db, body, user)


def _get(db: Session, rid: int) -> ScheduledReport:
    r = db.get(ScheduledReport, rid)
    if not r:
        raise HTTPException(404, "Scheduled report not found")
    return r


@router.put("/scheduled/{report_id}", response_model=ScheduledReportOut)
def update_scheduled(report_id: int, body: ScheduledReportCreate, db: Session = Depends(get_db),
                     user: User = Depends(write)):
    return report_service.update_scheduled(db, _get(db, report_id), body, user)


@router.delete("/scheduled/{report_id}", response_model=MessageResponse)
def delete_scheduled(report_id: int, db: Session = Depends(get_db), user: User = Depends(write)):
    r = _get(db, report_id)
    db.delete(r)
    audit_service.log_action(db, "report.schedule.delete", user, "scheduled_report", report_id)
    return {"message": "Scheduled report deleted"}


@router.post("/scheduled/{report_id}/run", response_model=MessageResponse)
def run_now(report_id: int, db: Session = Depends(get_db), user: User = Depends(write)):
    sent = report_service.run_scheduled(db, _get(db, report_id))
    audit_service.log_action(db, "report.schedule.run", user, "scheduled_report", report_id)
    return {"message": "Report emailed" if sent else "Report generated, but email is not configured or failed"}
