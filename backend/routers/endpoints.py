from typing import List, Optional
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from database import get_db
from dependencies import Pagination, require_permission
from models.endpoint import Endpoint
from models.user import User
from schemas.common import MessageResponse, PaginatedResponse
from schemas.compliance import ComplianceBreakdown, ComplianceHistoryOut
from schemas.endpoint import (BulkImportResult, EndpointCreate, EndpointOut, EndpointStatsOut, EndpointSummary,
                              EndpointUpdate)
from services import (compliance_service, endpoint_service, patch_service, software_service, update_service,
                      usb_service)
from utils import export
from utils.helpers import apply_sort, paginate

router = APIRouter(prefix="/api/endpoints", tags=["endpoints"])
read = require_permission("endpoints", "read")
write = require_permission("endpoints", "write")

SORTABLE = {"computer_name", "compliance_score", "last_checkin", "status", "operating_system", "ip_address",
            "logged_in_user", "created_at"}
MAX_IMPORT_BYTES = 5 * 1024 * 1024


class CommandRequest(BaseModel):
    endpoint_ids: List[int] = Field(..., min_length=1)
    command_type: str
    parameters: dict = Field(default_factory=dict)


# Commands an operator may queue directly; other types are issued by the feature-specific endpoints
GENERIC_COMMANDS = {"refresh_policies", "collect_inventory", "restart_agent", "reboot", "run_compliance_check"}


@router.get("", response_model=PaginatedResponse[EndpointOut])
def list_endpoints(p: Pagination = Depends(), search: Optional[str] = None, status: Optional[str] = None,
                   department_id: Optional[int] = None, group_id: Optional[int] = None,
                   min_score: Optional[float] = None, max_score: Optional[float] = None,
                   compliance: Optional[str] = None, os: Optional[str] = None,
                   include_decommissioned: bool = False,
                   db: Session = Depends(get_db), _: User = Depends(read)):
    q = endpoint_service.list_endpoints(db, search, status, department_id, group_id, min_score, max_score,
                                        compliance, os, include_decommissioned)
    q = apply_sort(q, Endpoint, p.sort_by or "computer_name", p.sort_dir, SORTABLE)
    return paginate(q, p.page, p.page_size)


@router.get("/stats", response_model=EndpointStatsOut)
def endpoint_stats(db: Session = Depends(get_db), _: User = Depends(read)):
    return endpoint_service.stats(db)


@router.get("/export")
def export_endpoints(format: str = Query("csv", pattern="^(csv|excel|pdf)$"), department_id: Optional[int] = None,
                     db: Session = Depends(get_db), _: User = Depends(read)):
    from services import report_service
    content, _title = report_service.generate(db, "endpoints", format, {"department_id": department_id})
    return export.file_response(content, format, "endpoints")


@router.post("", response_model=EndpointOut, status_code=201)
def create_endpoint(body: EndpointCreate, db: Session = Depends(get_db), user: User = Depends(write)):
    return endpoint_service.create_endpoint(db, body, user)


@router.post("/import", response_model=BulkImportResult)
async def bulk_import(file: UploadFile = File(...), db: Session = Depends(get_db), user: User = Depends(write)):
    if not (file.filename or "").lower().endswith(".csv"):
        raise HTTPException(400, "Upload a .csv file")
    content = await file.read(MAX_IMPORT_BYTES + 1)
    if len(content) > MAX_IMPORT_BYTES:
        raise HTTPException(413, "File too large (max 5 MB)")
    return endpoint_service.bulk_import(db, content, user)


@router.get("/import/template")
def import_template(_: User = Depends(read)):
    cols = ["computer_name", "asset_tag", "serial_number", "manufacturer", "model", "operating_system",
            "ip_address", "mac_address", "department", "location"]
    sample = [{"computer_name": "WS-FIN-001", "asset_tag": "AT-10001", "serial_number": "5CG1234XYZ",
               "manufacturer": "HP", "model": "EliteBook 840 G8", "operating_system": "Windows 11 Enterprise",
               "ip_address": "10.10.1.15", "mac_address": "00:1A:2B:3C:4D:5E", "department": "Finance",
               "location": "HQ Floor 3"}]
    return export.file_response(export.to_csv(cols, sample), "csv", "endpoint_import_template")


@router.post("/commands", response_model=MessageResponse)
def queue_command(body: CommandRequest, db: Session = Depends(get_db), user: User = Depends(write)):
    if body.command_type not in GENERIC_COMMANDS:
        raise HTTPException(422, f"command_type must be one of {sorted(GENERIC_COMMANDS)}")
    n = endpoint_service.queue_command(db, body.endpoint_ids, body.command_type, body.parameters, user)
    return {"message": f"Queued {body.command_type} for {n} endpoint(s)", "detail": {"queued": n}}


@router.get("/{endpoint_id}", response_model=EndpointOut)
def get_endpoint(endpoint_id: int, db: Session = Depends(get_db), _: User = Depends(read)):
    return endpoint_service.get_endpoint(db, endpoint_id)


@router.get("/{endpoint_id}/summary", response_model=EndpointSummary)
def get_summary(endpoint_id: int, db: Session = Depends(get_db), _: User = Depends(read)):
    return endpoint_service.summary(db, endpoint_service.get_endpoint(db, endpoint_id))


@router.put("/{endpoint_id}", response_model=EndpointOut)
def update_endpoint(endpoint_id: int, body: EndpointUpdate, db: Session = Depends(get_db),
                    user: User = Depends(write)):
    return endpoint_service.update_endpoint(db, endpoint_service.get_endpoint(db, endpoint_id), body, user)


@router.delete("/{endpoint_id}", response_model=MessageResponse)
def decommission_endpoint(endpoint_id: int, db: Session = Depends(get_db), user: User = Depends(write)):
    endpoint_service.decommission(db, endpoint_service.get_endpoint(db, endpoint_id), user)
    return {"message": "Endpoint decommissioned"}


@router.get("/{endpoint_id}/compliance", response_model=ComplianceBreakdown)
def compliance_breakdown(endpoint_id: int, db: Session = Depends(get_db), _: User = Depends(read)):
    return compliance_service.breakdown(db, endpoint_service.get_endpoint(db, endpoint_id))


@router.get("/{endpoint_id}/history", response_model=List[ComplianceHistoryOut])
def compliance_history(endpoint_id: int, days: int = Query(30, ge=1, le=365), db: Session = Depends(get_db),
                       _: User = Depends(read)):
    return endpoint_service.compliance_history(db, endpoint_service.get_endpoint(db, endpoint_id), days)


@router.get("/{endpoint_id}/policies")
def endpoint_policies(endpoint_id: int, db: Session = Depends(get_db), _: User = Depends(read)):
    return endpoint_service.endpoint_policies(db, endpoint_service.get_endpoint(db, endpoint_id))


@router.get("/{endpoint_id}/updates")
def endpoint_updates(endpoint_id: int, status: Optional[str] = None, p: Pagination = Depends(),
                     db: Session = Depends(get_db), _: User = Depends(read)):
    endpoint_service.get_endpoint(db, endpoint_id)
    return paginate(update_service.list_updates(db, endpoint_id, status), p.page, p.page_size, update_service.update_out)


@router.get("/{endpoint_id}/patches")
def endpoint_patches(endpoint_id: int, status: Optional[str] = None, p: Pagination = Depends(),
                     db: Session = Depends(get_db), _: User = Depends(read)):
    endpoint_service.get_endpoint(db, endpoint_id)
    return paginate(patch_service.endpoint_patches(db, endpoint_id, status), p.page, p.page_size,
                    patch_service.endpoint_patch_out)


@router.get("/{endpoint_id}/software")
def endpoint_software(endpoint_id: int, search: Optional[str] = None, include_system: bool = False,
                      p: Pagination = Depends(), db: Session = Depends(get_db), _: User = Depends(read)):
    endpoint_service.get_endpoint(db, endpoint_id)
    return paginate(software_service.list_inventory(db, endpoint_id, search, None, include_system),
                    p.page, p.page_size, software_service.software_out)


@router.get("/{endpoint_id}/usb-events")
def endpoint_usb(endpoint_id: int, p: Pagination = Depends(), db: Session = Depends(get_db),
                 _: User = Depends(read)):
    endpoint_service.get_endpoint(db, endpoint_id)
    return paginate(usb_service.list_events(db, endpoint_id), p.page, p.page_size, usb_service.event_out)


@router.get("/{endpoint_id}/commands")
def endpoint_commands(endpoint_id: int, db: Session = Depends(get_db), _: User = Depends(read)):
    cmds = endpoint_service.list_commands(db, endpoint_service.get_endpoint(db, endpoint_id))
    return [{"id": c.id, "command_type": c.command_type, "parameters": c.parameters, "status": c.status,
             "result_message": c.result_message, "created_at": c.created_at, "delivered_at": c.delivered_at,
             "completed_at": c.completed_at} for c in cmds]


@router.get("/{endpoint_id}/maintenance-windows")
def endpoint_windows(endpoint_id: int, db: Session = Depends(get_db), _: User = Depends(read)):
    endpoint_service.get_endpoint(db, endpoint_id)
    return update_service.windows_for_endpoint(db, endpoint_id)
