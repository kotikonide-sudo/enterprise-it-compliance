from typing import List, Optional
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from database import get_db
from dependencies import Pagination, require_permission
from models.user import User
from schemas.antivirus import AntivirusOut, AntivirusOverview
from schemas.common import MessageResponse, PaginatedResponse
from services import antivirus_service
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
