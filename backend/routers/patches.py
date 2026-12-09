from typing import List, Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from database import get_db
from dependencies import Pagination, require_permission
from models.user import User
from schemas.common import MessageResponse, PaginatedResponse
from schemas.patch import (EndpointPatchOut, PatchCreate, PatchDeployRequest, PatchOut, PatchOverview,
                           VulnerableEndpoint)
from services import patch_service
from utils import export
from utils.helpers import paginate

router = APIRouter(prefix="/api/patches", tags=["patches"])
read = require_permission("patches", "read")
write = require_permission("patches", "write")


@router.get("/overview", response_model=PatchOverview)
def overview(db: Session = Depends(get_db), _: User = Depends(read)):
    return patch_service.overview(db)


@router.get("/vulnerable-endpoints", response_model=List[VulnerableEndpoint])
def vulnerable(limit: int = Query(100, le=1000), db: Session = Depends(get_db), _: User = Depends(read)):
    return patch_service.vulnerable_endpoints(db, limit)


@router.get("", response_model=PaginatedResponse[PatchOut])
def list_patches(p: Pagination = Depends(), severity: Optional[str] = None, search: Optional[str] = None,
                 only_missing: bool = False, include_superseded: bool = False,
                 db: Session = Depends(get_db), _: User = Depends(read)):
    q = patch_service.list_patches(db, severity, search, only_missing, include_superseded)
    return paginate(q, p.page, p.page_size, patch_service.patch_row_out)


@router.get("/export")
def export_patches(format: str = Query("csv", pattern=export.FORMAT), severity: Optional[str] = None,
                   search: Optional[str] = None, only_missing: bool = False, include_superseded: bool = False,
                   db: Session = Depends(get_db), _: User = Depends(read)):
    q = patch_service.list_patches(db, severity, search, only_missing, include_superseded)
    return export.export_query(
        format, q, patch_service.patch_row_out,
        ["patch_id", "kb_article", "title", "severity", "release_date", "missing_count", "failed_count",
         "installed_count", "cve_ids", "is_superseded"],
        ["Patch", "KB", "Title", "Severity", "Released", "Missing on", "Failed on", "Installed on", "CVEs",
         "Superseded"],
        "Security patches", "patches")


@router.post("", response_model=PatchOut, status_code=201)
def create_patch(body: PatchCreate, db: Session = Depends(get_db), user: User = Depends(write)):
    return patch_service.create_patch(db, body, user)


@router.post("/deploy", response_model=MessageResponse)
def deploy(body: PatchDeployRequest, db: Session = Depends(get_db), user: User = Depends(write)):
    result = patch_service.deploy(db, body, user)
    return {"message": result.get("message") or f"Patch installation queued on {result['queued']} endpoint(s)",
            "detail": result}


@router.get("/{patch_id}", response_model=PatchOut)
def get_patch(patch_id: int, db: Session = Depends(get_db), _: User = Depends(read)):
    return patch_service.get_patch(db, patch_id)


@router.put("/{patch_id}", response_model=PatchOut)
def update_patch(patch_id: int, body: PatchCreate, db: Session = Depends(get_db), user: User = Depends(write)):
    return patch_service.update_patch(db, patch_service.get_patch(db, patch_id), body, user)


@router.get("/{patch_id}/endpoints", response_model=PaginatedResponse[EndpointPatchOut])
def patch_endpoints(patch_id: int, p: Pagination = Depends(), status: Optional[str] = None,
                    db: Session = Depends(get_db), _: User = Depends(read)):
    patch_service.get_patch(db, patch_id)
    return paginate(patch_service.patch_endpoints(db, patch_id, status), p.page, p.page_size,
                    patch_service.endpoint_patch_out)
