from typing import List, Optional
from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from database import get_db
from dependencies import Pagination, require_permission
from models.user import User
from schemas.common import MessageResponse, PaginatedResponse
from schemas.update import (MaintenanceWindowCreate, MaintenanceWindowOut, UpdateAggregate, UpdateDeployRequest,
                            UpdateOut, UpdateOverview)
from services import update_service
from utils import export

router = APIRouter(prefix="/api/updates", tags=["updates"])
read = require_permission("updates", "read")
write = require_permission("updates", "write")


class EndpointIds(BaseModel):
    endpoint_ids: List[int] = Field(..., min_length=1)


@router.get("/overview", response_model=UpdateOverview)
def overview(db: Session = Depends(get_db), _: User = Depends(read)):
    return update_service.overview(db)


@router.get("", response_model=PaginatedResponse[UpdateOut])
def list_updates(p: Pagination = Depends(), endpoint_id: Optional[int] = None, status: Optional[str] = None,
                 classification: Optional[str] = None, severity: Optional[str] = None, search: Optional[str] = None,
                 db: Session = Depends(get_db), _: User = Depends(read)):
    from utils.helpers import paginate
    q = update_service.list_updates(db, endpoint_id, status, classification, severity, search)
    return paginate(q, p.page, p.page_size, update_service.update_out)


@router.get("/export")
def export_updates(format: str = Query("csv", pattern=export.FORMAT), endpoint_id: Optional[int] = None,
                   status: Optional[str] = None, classification: Optional[str] = None,
                   severity: Optional[str] = None, search: Optional[str] = None,
                   db: Session = Depends(get_db), _: User = Depends(read)):
    """One row per computer and update, e.g. status=missing for every update each machine still lacks."""
    q = update_service.list_updates(db, endpoint_id, status, classification, severity, search)
    return export.export_query(
        format, q, update_service.update_out,
        ["computer_name", "kb_article", "title", "classification", "severity", "status", "install_date",
         "failure_reason", "detected_at"],
        ["Computer", "KB", "Title", "Classification", "Severity", "Status", "Installed", "Failure reason",
         "Detected"],
        "Windows updates", "windows_updates")


@router.get("/catalog", response_model=List[UpdateAggregate])
def catalog(status: Optional[str] = None, classification: Optional[str] = None, search: Optional[str] = None,
            db: Session = Depends(get_db), _: User = Depends(read)):
    return update_service.aggregate(db, status, classification, search)


@router.post("/deploy", response_model=MessageResponse)
def deploy(body: UpdateDeployRequest, db: Session = Depends(get_db), user: User = Depends(write)):
    result = update_service.deploy(db, body, user)
    return {"message": f"Update installation queued on {result['queued']} endpoint(s)", "detail": result}


@router.post("/scan", response_model=MessageResponse)
def scan(body: EndpointIds, db: Session = Depends(get_db), user: User = Depends(write)):
    n = update_service.scan(db, body.endpoint_ids, user)
    return {"message": f"Update scan queued on {n} endpoint(s)"}


@router.get("/maintenance-windows", response_model=List[MaintenanceWindowOut])
def list_windows(db: Session = Depends(get_db), _: User = Depends(read)):
    return update_service.list_windows(db)


@router.post("/maintenance-windows", response_model=MaintenanceWindowOut, status_code=201)
def create_window(body: MaintenanceWindowCreate, db: Session = Depends(get_db), user: User = Depends(write)):
    return update_service.create_window(db, body, user)


@router.put("/maintenance-windows/{window_id}", response_model=MaintenanceWindowOut)
def update_window(window_id: int, body: MaintenanceWindowCreate, db: Session = Depends(get_db),
                  user: User = Depends(write)):
    return update_service.update_window(db, window_id, body, user)


@router.delete("/maintenance-windows/{window_id}", response_model=MessageResponse)
def delete_window(window_id: int, db: Session = Depends(get_db), user: User = Depends(write)):
    update_service.delete_window(db, window_id, user)
    return {"message": "Maintenance window deleted"}
