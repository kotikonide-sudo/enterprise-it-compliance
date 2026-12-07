"""Endpoints used by the PowerShell agent (agent/ComplianceAgent.ps1), not by the UI."""
import hmac
from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from sqlalchemy.orm import Session
from config import settings
from database import get_db
from dependencies import get_current_agent
from middleware.rate_limiter import AGENT_REGISTER_LIMIT, limiter
from models.endpoint import Endpoint
from schemas.agent import AgentCheckinRequest, AgentCheckinResponse, AgentRegisterRequest, AgentRegisterResponse
from services import audit_service, endpoint_service, update_service

router = APIRouter(prefix="/api/agent", tags=["agent"])


@router.post("/register", response_model=AgentRegisterResponse)
@limiter.limit(AGENT_REGISTER_LIMIT)
def register(request: Request, body: AgentRegisterRequest,
             x_agent_secret: str = Header(..., alias="X-Agent-Secret"), db: Session = Depends(get_db)):
    if not hmac.compare_digest(x_agent_secret.encode(), settings.AGENT_SECRET.encode()):
        audit_service.log_action(db, "agent.register", None, "endpoint", None, result="failure",
                                 username=f"agent:{body.computer_name}", details="Bad registration secret")
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid registration secret")
    return endpoint_service.register_agent(db, body)


@router.post("/checkin", response_model=AgentCheckinResponse)
@limiter.limit("60/minute")
def checkin(request: Request, body: AgentCheckinRequest, db: Session = Depends(get_db),
            endpoint: Endpoint = Depends(get_current_agent)):
    return endpoint_service.ingest_checkin(db, endpoint, body)


@router.get("/config")
def agent_config(db: Session = Depends(get_db), endpoint: Endpoint = Depends(get_current_agent)):
    from services import settings_service
    return {
        "checkin_interval": settings_service.get_int(db, "agent_checkin_interval"),
        "maintenance_windows": update_service.windows_for_endpoint(db, endpoint.id),
        "software_inventory_hours": 24,
        "screen_lock_max_seconds": settings_service.get_int(db, "screen_lock_max_seconds"),
    }
