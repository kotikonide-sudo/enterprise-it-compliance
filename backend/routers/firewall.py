from typing import List, Optional
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from database import get_db
from dependencies import Pagination, require_permission
from models.user import User
from schemas.common import MessageResponse, PaginatedResponse
from schemas.firewall import FirewallOut, FirewallOverview
from services import firewall_service
from utils.helpers import paginate

router = APIRouter(prefix="/api/firewall", tags=["firewall"])
read = require_permission("firewall", "read")
write = require_permission("firewall", "write")


class EndpointIds(BaseModel):
    endpoint_ids: List[int] = Field(..., min_length=1)


@router.get("/overview", response_model=FirewallOverview)
def overview(db: Session = Depends(get_db), _: User = Depends(read)):
    return firewall_service.overview(db)


@router.get("", response_model=PaginatedResponse[FirewallOut])
def list_status(p: Pagination = Depends(), state: Optional[str] = None, search: Optional[str] = None,
                is_compliant: Optional[bool] = None, db: Session = Depends(get_db), _: User = Depends(read)):
    return paginate(firewall_service.list_status(db, state, search, is_compliant), p.page, p.page_size,
                    firewall_service.fw_out)


@router.get("/endpoint/{endpoint_id}", response_model=FirewallOut)
def endpoint_status(endpoint_id: int, db: Session = Depends(get_db), _: User = Depends(read)):
    return firewall_service.fw_out(firewall_service.get_for_endpoint(db, endpoint_id))


@router.post("/enable", response_model=MessageResponse)
def enable(body: EndpointIds, db: Session = Depends(get_db), user: User = Depends(write)):
    n = firewall_service.request_enable(db, body.endpoint_ids, user)
    return {"message": f"Firewall enable queued on {n} endpoint(s)"}
