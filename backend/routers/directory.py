from typing import List, Literal, Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from database import get_db
from dependencies import Pagination, require_permission
from models.directory import DirectoryComputer
from models.user import User
from schemas.common import PaginatedResponse
from schemas.directory import AgentNotInDirectory, DirectoryComputerOut, DirectorySummary
from services import directory_service
from utils import export
from utils.helpers import apply_sort, paginate

# Computer accounts are endpoint inventory, so they share the endpoints permission
router = APIRouter(prefix="/api/directory", tags=["directory"])
read = require_permission("endpoints", "read")

SORTABLE = {"name", "ou", "operating_system", "last_logon", "when_created", "enabled"}


@router.get("/summary", response_model=DirectorySummary)
def summary(db: Session = Depends(get_db), _: User = Depends(read)):
    return directory_service.summary(db)


@router.get("/computers", response_model=PaginatedResponse[DirectoryComputerOut])
def list_computers(p: Pagination = Depends(), search: Optional[str] = None,
                   coverage: Optional[Literal["managed", "missing_agent", "stale", "disabled"]] = None,
                   os: Optional[str] = None, db: Session = Depends(get_db), _: User = Depends(read)):
    q = directory_service.list_computers(db, search, coverage, os)
    q = apply_sort(q, DirectoryComputer, p.sort_by or "name", p.sort_dir, SORTABLE)
    return paginate(q, p.page, p.page_size, directory_service.computer_out)


EXPORT_COLUMNS = ["name", "dns_hostname", "ou", "operating_system", "os_version", "enabled", "last_logon",
                  "when_created", "description", "coverage", "endpoint_status", "compliance_score", "last_checkin"]
EXPORT_HEADERS = ["Name", "DNS name", "OU", "Operating system", "OS version", "Enabled", "Last AD logon",
                  "Created", "Description", "Agent", "Endpoint status", "Compliance", "Last check-in"]
COVERAGE_LABELS = {"managed": "Agent installed", "missing_agent": "No agent", "stale": "Stale",
                   "disabled": "Disabled in AD"}


@router.get("/computers/export")
def export_computers(format: str = Query("csv", pattern="^(csv|excel|pdf)$"), search: Optional[str] = None,
                     coverage: Optional[Literal["managed", "missing_agent", "stale", "disabled"]] = None,
                     os: Optional[str] = None, db: Session = Depends(get_db), _: User = Depends(read)):
    """The same filters as the list, e.g. coverage=missing_agent for the machines that still need an agent."""
    q = directory_service.list_computers(db, search, coverage, os).order_by(DirectoryComputer.name)
    rows = [{**r, "coverage": COVERAGE_LABELS[r["coverage"]]} for r in map(directory_service.computer_out, q)]
    title = f"AD computers: {COVERAGE_LABELS[coverage]}" if coverage else "AD computers"
    content = export.render(format, EXPORT_COLUMNS, rows, EXPORT_HEADERS, title=title)
    return export.file_response(content, format, f"ad_computers_{coverage}" if coverage else "ad_computers")


@router.get("/agents-not-in-directory", response_model=List[AgentNotInDirectory])
def agents_not_in_directory(db: Session = Depends(get_db), _: User = Depends(read)):
    return directory_service.agents_not_in_directory(db)
