from typing import List, Optional
from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from database import get_db
from dependencies import Pagination, require_permission
from models.user import User
from schemas.antivirus import AntivirusOut, AntivirusOverview
from schemas.common import MessageResponse, PaginatedResponse
from services import antivirus_service
from utils import export
from utils.helpers import paginate

router = APIRouter(prefix="/api/antivirus", tags=["antivirus"])
read = require_permission("antivirus", "read")
write = require_permission("antivirus", "write")


class ScanBody(BaseModel):
    endpoint_ids: List[int] = Field(..., min_length=1)
    scan_type: str = "quick"


class EndpointIds(BaseModel):
    endpoint_ids: List[int] = Field(..., min_length=1)


@router.get("/overview", response_model=AntivirusOverview)
def overview(db: Session = Depends(get_db), _: User = Depends(read)):
    return antivirus_service.overview(db)


@router.get("", response_model=PaginatedResponse[AntivirusOut])
def list_status(p: Pagination = Depends(), issue: Optional[str] = None, search: Optional[str] = None,
                is_compliant: Optional[bool] = None, db: Session = Depends(get_db), _: User = Depends(read)):
    return paginate(antivirus_service.list_status(db, issue, search, is_compliant), p.page, p.page_size,
                    antivirus_service.av_out)


@router.get("/export")
def export_status(format: str = Query("csv", pattern=export.FORMAT), issue: Optional[str] = None,
                  search: Optional[str] = None, is_compliant: Optional[bool] = None,
                  db: Session = Depends(get_db), _: User = Depends(read)):
    return export.export_query(
        format, antivirus_service.list_status(db, issue, search, is_compliant), antivirus_service.av_out,
        ["computer_name", "product_name", "product_version", "is_installed", "real_time_protection", "service_status",
         "definition_version", "definition_date", "definition_age_days", "last_scan_date", "last_scan_type",
         "threats_detected", "is_compliant", "checked_at"],
        ["Computer", "Product", "Version", "Installed", "Real-time protection", "Service", "Definitions",
         "Definitions date", "Definitions age (days)", "Last scan", "Scan type", "Threats", "Compliant", "Checked"],
        "Antivirus status", "antivirus")


@router.get("/endpoint/{endpoint_id}", response_model=AntivirusOut)
def endpoint_status(endpoint_id: int, db: Session = Depends(get_db), _: User = Depends(read)):
    return antivirus_service.av_out(antivirus_service.get_for_endpoint(db, endpoint_id))


@router.post("/scan", response_model=MessageResponse)
def scan(body: ScanBody, db: Session = Depends(get_db), user: User = Depends(write)):
    n = antivirus_service.request_scan(db, body.endpoint_ids, body.scan_type, user)
    return {"message": f"{body.scan_type.title()} scan queued on {n} endpoint(s)"}


@router.post("/update-definitions", response_model=MessageResponse)
def update_definitions(body: EndpointIds, db: Session = Depends(get_db), user: User = Depends(write)):
    n = antivirus_service.request_definition_update(db, body.endpoint_ids, user)
    return {"message": f"Definition update queued on {n} endpoint(s)"}
