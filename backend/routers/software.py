from typing import List, Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from database import get_db
from dependencies import Pagination, require_permission
from models.user import User
from schemas.common import MessageResponse, PaginatedResponse
from schemas.software import SoftwareListCreate, SoftwareListOut, SoftwareOut, SoftwareOverview
from services import software_service
from utils import export
from utils.helpers import paginate

router = APIRouter(prefix="/api/software", tags=["software"])
read = require_permission("software", "read")
write = require_permission("software", "write")


@router.get("/overview", response_model=SoftwareOverview)
def overview(db: Session = Depends(get_db), _: User = Depends(read)):
    return software_service.overview(db)


@router.get("/catalog")
def catalog(search: Optional[str] = None, page: int = 1, page_size: int = Query(50, le=500),
            db: Session = Depends(get_db), _: User = Depends(read)):
    res = software_service.aggregate(db, search, page_size, (max(page, 1) - 1) * page_size)
    return {**res, "page": page, "page_size": page_size,
            "pages": (res["total"] + page_size - 1) // page_size}


@router.get("/catalog/endpoints")
def title_endpoints(name: str, db: Session = Depends(get_db), _: User = Depends(read)):
    return [{"endpoint_id": i, "computer_name": n, "version": v, "install_date": d}
            for i, n, v, d in software_service.endpoints_with_title(db, name)]


@router.get("/inventory", response_model=PaginatedResponse[SoftwareOut])
def inventory(p: Pagination = Depends(), endpoint_id: Optional[int] = None, search: Optional[str] = None,
              publisher: Optional[str] = None, include_system: bool = False,
              db: Session = Depends(get_db), _: User = Depends(read)):
    q = software_service.list_inventory(db, endpoint_id, search, publisher, include_system)
    return paginate(q, p.page, p.page_size, software_service.software_out)


@router.get("/inventory/export")
def export_inventory(format: str = Query("csv", pattern=export.FORMAT), endpoint_id: Optional[int] = None,
                     search: Optional[str] = None, publisher: Optional[str] = None, include_system: bool = False,
                     db: Session = Depends(get_db), _: User = Depends(read)):
    """Installed software, one row per computer and title."""
    q = software_service.list_inventory(db, endpoint_id, search, publisher, include_system)
    return export.export_query(
        format, q, software_service.software_out,
        ["computer_name", "name", "version", "publisher", "install_date", "install_location", "size_bytes",
         "detected_at"],
        ["Computer", "Name", "Version", "Publisher", "Installed", "Location", "Size (bytes)", "Detected"],
        "Installed software", "software")


@router.get("/lists", response_model=List[SoftwareListOut])
def lists(list_type: Optional[str] = None, db: Session = Depends(get_db), _: User = Depends(read)):
    return software_service.list_entries(db, list_type)


@router.post("/lists", response_model=SoftwareListOut, status_code=201)
def add_entry(body: SoftwareListCreate, db: Session = Depends(get_db), user: User = Depends(write)):
    return software_service.add_entry(db, body, user)


@router.delete("/lists/{entry_id}", response_model=MessageResponse)
def remove_entry(entry_id: int, db: Session = Depends(get_db), user: User = Depends(write)):
    software_service.remove_entry(db, entry_id, user)
    return {"message": "Entry removed"}
