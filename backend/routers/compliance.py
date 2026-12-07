from typing import List, Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from database import get_db
from dependencies import require_permission
from models.compliance import ComplianceWeight
from models.group import EndpointGroupMember
from models.user import User
from schemas.common import MessageResponse
from schemas.compliance import (ComplianceWeightOut, ComplianceWeightUpdate, DashboardSummary, DepartmentCompliance,
                                PolicyViolationSummary, RecentCheckin, TrendPoint)
from services import alert_service, audit_service, compliance_service, policy_service

router = APIRouter(prefix="/api/compliance", tags=["compliance"])
read = require_permission("compliance", "read")
write = require_permission("compliance", "write")


@router.get("/dashboard", response_model=DashboardSummary)
def dashboard(db: Session = Depends(get_db), _: User = Depends(read)):
    return compliance_service.dashboard_summary(db)


@router.get("/trend", response_model=List[TrendPoint])
def trend(days: int = Query(30, ge=1, le=365), department_id: Optional[int] = None, group_id: Optional[int] = None,
          db: Session = Depends(get_db), _: User = Depends(read)):
    ids = None
    if group_id:
        ids = [e for (e,) in db.query(EndpointGroupMember.endpoint_id).filter(EndpointGroupMember.group_id == group_id)]
    return compliance_service.compliance_trend(db, days, department_id, ids)


@router.get("/departments", response_model=List[DepartmentCompliance])
def by_department(db: Session = Depends(get_db), _: User = Depends(read)):
    return compliance_service.department_compliance(db)


@router.get("/categories")
def by_category(db: Session = Depends(get_db), _: User = Depends(read)):
    return compliance_service.latest_category_averages(db)


@router.get("/violations", response_model=List[PolicyViolationSummary])
def top_violations(limit: int = 10, db: Session = Depends(get_db), _: User = Depends(read)):
    return policy_service.violation_summary(db, limit)


@router.get("/recent-checkins", response_model=List[RecentCheckin])
def recent_checkins(limit: int = Query(10, le=100), db: Session = Depends(get_db), _: User = Depends(read)):
    return compliance_service.recent_checkins(db, limit)


@router.get("/recent-alerts")
def recent_alerts(limit: int = Query(10, le=100), db: Session = Depends(get_db), _: User = Depends(read)):
    return [alert_service.alert_out(a) for a in
            alert_service.list_alerts(db, include_muted=False, active_only=True).limit(limit)]


@router.get("/weights", response_model=List[ComplianceWeightOut])
def get_weights(db: Session = Depends(get_db), _: User = Depends(read)):
    return db.query(ComplianceWeight).order_by(ComplianceWeight.category).all()


@router.put("/weights", response_model=List[ComplianceWeightOut])
def set_weights(body: List[ComplianceWeightUpdate], db: Session = Depends(get_db), user: User = Depends(write)):
    before = {w.category: {"weight": float(w.weight), "threshold": float(w.threshold), "is_enabled": w.is_enabled}
              for w in db.query(ComplianceWeight)}
    for item in body:
        w = db.query(ComplianceWeight).filter(ComplianceWeight.category == item.category).first()
        if w is None:
            w = ComplianceWeight(category=item.category)
            db.add(w)
        w.weight, w.threshold, w.is_enabled, w.updated_by = item.weight, item.threshold, item.is_enabled, user.id
    audit_service.log_action(db, "compliance.weights.update", user, "compliance_weights", None, before,
                             {i.category: {"weight": float(i.weight), "threshold": float(i.threshold),
                                           "is_enabled": i.is_enabled} for i in body})
    return db.query(ComplianceWeight).order_by(ComplianceWeight.category).all()


@router.post("/recalculate", response_model=MessageResponse)
def recalculate(db: Session = Depends(get_db), user: User = Depends(write)):
    n = compliance_service.recalculate_all(db)
    audit_service.log_action(db, "compliance.recalculate", user, details=f"{n} endpoints")
    return {"message": f"Recalculated compliance for {n} endpoints"}
