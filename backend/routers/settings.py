import platform
import time
from typing import List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from config import settings as app_settings
from database import engine, get_db
from dependencies import get_current_user, require_permission
from models.endpoint import Endpoint
from models.policy import Policy
from models.settings import AgentVersion, SystemSetting
from models.user import User
from schemas.common import MessageResponse
from schemas.settings import (AgentVersionCreate, AgentVersionOut, SettingsBulkUpdate, SystemInfo, SystemSettingOut)
from services import audit_service, compliance_service, settings_service

router = APIRouter(prefix="/api/settings", tags=["settings"])
read = require_permission("settings", "read")
write = require_permission("settings", "write")

APP_VERSION = "1.0.0"
STARTED_AT = time.time()


@router.get("", response_model=List[SystemSettingOut])
def list_settings(category: str | None = None, db: Session = Depends(get_db), _: User = Depends(read)):
    q = db.query(SystemSetting)
    if category:
        q = q.filter(SystemSetting.category == category)
    return q.order_by(SystemSetting.category, SystemSetting.setting_key).all()


@router.get("/effective")
def effective(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    """Defaults merged with stored values. Readable by any signed-in user (the UI needs thresholds)."""
    stored = {s.setting_key: s.setting_value for s in db.query(SystemSetting)}
    return {**settings_service.DEFAULTS, **stored}


@router.put("", response_model=MessageResponse)
def bulk_update(body: SettingsBulkUpdate, db: Session = Depends(get_db), user: User = Depends(write)):
    before = {}
    for key, value in body.settings.items():
        if key not in settings_service.DEFAULTS and not db.query(SystemSetting).filter_by(setting_key=key).first():
            raise HTTPException(422, f"Unknown setting '{key}'")
        before[key] = settings_service.get_setting(db, key)
        settings_service.set_setting(db, key, value, user.id)
    audit_service.log_action(db, "settings.update", user, "system_settings", None, before, body.settings)
    if "bitlocker_exempt_names" in body.settings:
        db.flush()
        compliance_service.recalculate_all(db)  # scores change at once, not at each machine's next check-in
    return {"message": f"Updated {len(body.settings)} setting(s)"}


@router.get("/agent-versions", response_model=List[AgentVersionOut])
def agent_versions(db: Session = Depends(get_db), _: User = Depends(read)):
    return db.query(AgentVersion).order_by(AgentVersion.released_at.desc()).all()


@router.post("/agent-versions", response_model=AgentVersionOut, status_code=201)
def add_agent_version(body: AgentVersionCreate, db: Session = Depends(get_db), user: User = Depends(write)):
    if db.query(AgentVersion).filter(AgentVersion.version == body.version).first():
        raise HTTPException(409, "Version already exists")
    if body.is_current:
        db.query(AgentVersion).update({AgentVersion.is_current: False})
    v = AgentVersion(**body.model_dump())
    db.add(v)
    db.flush()
    audit_service.log_action(db, "agent_version.create", user, "agent_version", v.id, new_value=body.model_dump())
    db.refresh(v)
    return v


@router.post("/agent-versions/{version_id}/make-current", response_model=AgentVersionOut)
def make_current(version_id: int, db: Session = Depends(get_db), user: User = Depends(write)):
    v = db.get(AgentVersion, version_id)
    if not v:
        raise HTTPException(404, "Version not found")
    db.query(AgentVersion).update({AgentVersion.is_current: False})
    v.is_current = True
    audit_service.log_action(db, "agent_version.make_current", user, "agent_version", v.id, details=v.version)
    db.refresh(v)
    return v


@router.get("/system-info", response_model=SystemInfo)
def system_info(db: Session = Depends(get_db), _: User = Depends(read)):
    current = db.query(AgentVersion).filter(AgentVersion.is_current == True).first()
    return {
        "version": APP_VERSION,
        "environment": app_settings.ENVIRONMENT,
        "database": engine.dialect.name,
        "python_version": platform.python_version(),
        "uptime_seconds": int(time.time() - STARTED_AT),
        "endpoint_count": db.query(Endpoint).filter(Endpoint.status != "decommissioned").count(),
        "user_count": db.query(User).filter(User.is_active == True).count(),
        "policy_count": db.query(Policy).count(),
        "current_agent_version": current.version if current else None,
    }
