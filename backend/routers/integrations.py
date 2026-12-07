from typing import List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from database import get_db
from dependencies import require_permission
from models.integration import Integration
from models.user import User
from schemas.common import MessageResponse
from schemas.directory import DirectorySyncResult
from schemas.integration import IntegrationCreate, IntegrationOut, IntegrationTestResult, IntegrationUpdate
from services import directory_service, integration_service

router = APIRouter(prefix="/api/integrations", tags=["integrations"])
read = require_permission("integrations", "read")
write = require_permission("integrations", "write")


@router.get("", response_model=List[IntegrationOut])
def list_integrations(db: Session = Depends(get_db), _: User = Depends(read)):
    return [integration_service.integration_out(i) for i in db.query(Integration).order_by(Integration.name)]


@router.get("/types")
def integration_types(_: User = Depends(read)):
    return integration_service.REQUIRED_KEYS


@router.post("", response_model=IntegrationOut, status_code=201)
def create(body: IntegrationCreate, db: Session = Depends(get_db), user: User = Depends(write)):
    return integration_service.integration_out(integration_service.create(db, body, user))


@router.get("/{integration_id}", response_model=IntegrationOut)
def get(integration_id: int, db: Session = Depends(get_db), _: User = Depends(read)):
    return integration_service.integration_out(integration_service.get(db, integration_id))


@router.put("/{integration_id}", response_model=IntegrationOut)
def update(integration_id: int, body: IntegrationUpdate, db: Session = Depends(get_db), user: User = Depends(write)):
    i = integration_service.update(db, integration_service.get(db, integration_id), body, user)
    return integration_service.integration_out(i)


@router.delete("/{integration_id}", response_model=MessageResponse)
def delete(integration_id: int, db: Session = Depends(get_db), user: User = Depends(write)):
    integration_service.delete(db, integration_service.get(db, integration_id), user)
    return {"message": "Integration deleted"}


@router.post("/{integration_id}/test", response_model=IntegrationTestResult)
def test(integration_id: int, db: Session = Depends(get_db), user: User = Depends(write)):
    return integration_service.test_connection(db, integration_service.get(db, integration_id), user)


@router.post("/{integration_id}/sync", response_model=DirectorySyncResult)
def sync(integration_id: int, db: Session = Depends(get_db), user: User = Depends(write)):
    """Pull computer accounts now (Active Directory integrations only). Failures are reported, not raised."""
    i = integration_service.get(db, integration_id)
    if i.integration_type != "active_directory":
        raise HTTPException(400, "Only Active Directory integrations can be synced")
    return directory_service.sync(db, i, user)
