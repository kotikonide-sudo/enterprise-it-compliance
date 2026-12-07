from datetime import datetime
from typing import Dict, List, Optional, Set
from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session
from models.endpoint import Endpoint, AgentCommand
from models.group import EndpointGroup, EndpointGroupMember
from models.policy import Policy, PolicyAssignment, PolicyException, PolicyResult
from models.settings import Department
from models.user import User
from schemas.policy import PolicyCreate, PolicyUpdate, PolicyAssignmentCreate
from services import audit_service
from utils.helpers import generate_identifier, model_to_dict

# Which deployment stages reach which targets
LIVE_STATUSES = {"testing", "pilot", "deployed"}

# Default settings templates per category, so the UI can pre-fill the form
POLICY_TEMPLATES: Dict[str, dict] = {
    "usb": {"storage_access": "block", "allow_hid": True, "allow_printers": True, "log_events": True,
            "allowlist_enforced": True},
    "windows_update": {"auto_install": True, "max_pending_days": 14, "allow_reboot": False,
                       "deferral_days_quality": 0, "deferral_days_feature": 180},
    "security_patch": {"max_critical_age_days": 7, "max_high_age_days": 14, "max_medium_age_days": 30},
    "antivirus": {"require_realtime": True, "max_definition_age_days": 3, "max_scan_age_days": 7,
                  "required_product": "Windows Defender"},
    "firewall": {"domain_enabled": True, "private_enabled": True, "public_enabled": True,
                 "public_inbound_action": "Block"},
    "bitlocker": {"require_encryption": True, "encryption_method": "XtsAes256", "require_tpm": True},
    "software": {"enforce_blocklist": True, "auto_uninstall": False},
    "account_security": {"max_local_admins": 2, "require_laps": True, "disable_guest": True,
                         "min_password_length": 14},
    "screen_lock": {"max_timeout_seconds": 900, "require_password_on_wake": True},
    "custom": {"script": "", "expected_output": ""},
}


def get_policy(db: Session, policy_pk: int) -> Policy:
    policy = db.query(Policy).filter(Policy.id == policy_pk).first()
    if not policy:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Policy not found")
    return policy


def list_policies(db: Session, category: Optional[str] = None, deployment_status: Optional[str] = None,
                  search: Optional[str] = None, is_enabled: Optional[bool] = None):
    q = db.query(Policy)
    if category:
        q = q.filter(Policy.category == category)
    if deployment_status:
        q = q.filter(Policy.deployment_status == deployment_status)
    if is_enabled is not None:
        q = q.filter(Policy.is_enabled == is_enabled)
    if search:
        like = f"%{search}%"
        q = q.filter((Policy.name.like(like)) | (Policy.policy_id.like(like)) | (Policy.description.like(like)))
    return q.order_by(Policy.priority.asc(), Policy.name.asc())


def create_policy(db: Session, data: PolicyCreate, user: User) -> Policy:
    policy_id = data.policy_id or generate_identifier("POL")
    if db.query(Policy).filter(Policy.policy_id == policy_id).first():
        raise HTTPException(status.HTTP_409_CONFLICT, "Policy ID already exists")
    settings = {**POLICY_TEMPLATES.get(data.category, {}), **(data.settings or {})}
    policy = Policy(**data.model_dump(exclude={"policy_id", "settings"}), policy_id=policy_id,
                    settings=settings, created_by=user.id)
    db.add(policy)
    db.flush()
    audit_service.log_action(db, "policy.create", user, "policy", policy.id, new_value=model_to_dict(policy))
    db.refresh(policy)
    return policy


def update_policy(db: Session, policy: Policy, data: PolicyUpdate, user: User) -> Policy:
    before = model_to_dict(policy)
    changes = data.model_dump(exclude_unset=True)
    for k, v in changes.items():
        setattr(policy, k, v)
    if {"settings", "compliance_rules", "enforcement_mode"} & changes.keys():
        policy.version = (policy.version or 1) + 1
        _queue_policy_refresh(db, policy, user)
    audit_service.log_action(db, "policy.update", user, "policy", policy.id, before, model_to_dict(policy))
    db.refresh(policy)
    return policy


def delete_policy(db: Session, policy: Policy, user: User) -> None:
    if policy.deployment_status == "deployed":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Retire a deployed policy before deleting it")
    before = model_to_dict(policy)
    db.query(PolicyException).filter(PolicyException.policy_id == policy.id).delete()
    db.delete(policy)
    audit_service.log_action(db, "policy.delete", user, "policy", before["id"], previous_value=before)


def clone_policy(db: Session, policy: Policy, user: User) -> Policy:
    clone = Policy(policy_id=generate_identifier("POL"), name=f"{policy.name} (copy)", category=policy.category,
                   description=policy.description, settings=dict(policy.settings or {}),
                   compliance_rules=dict(policy.compliance_rules or {}), priority=policy.priority,
                   enforcement_mode=policy.enforcement_mode, is_enabled=False, created_by=user.id)
    db.add(clone)
    db.flush()
    audit_service.log_action(db, "policy.clone", user, "policy", clone.id, details=f"Cloned from {policy.policy_id}")
    db.refresh(clone)
    return clone


def set_deployment_status(db: Session, policy: Policy, new_status: str, user: User) -> Policy:
    allowed = {
        "draft": {"testing", "pilot", "deployed", "retired"},
        "testing": {"draft", "pilot", "deployed", "retired"},
        "pilot": {"testing", "deployed", "retired"},
        "deployed": {"pilot", "retired"},
        "retired": {"draft"},
    }
    if new_status != policy.deployment_status and new_status not in allowed[policy.deployment_status]:
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                            f"Cannot move policy from {policy.deployment_status} to {new_status}")
    if new_status in ("pilot", "deployed") and not policy.assignments:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Assign the policy to at least one target before deploying")
    old = policy.deployment_status
    policy.deployment_status = new_status
    if new_status in LIVE_STATUSES:
        _queue_policy_refresh(db, policy, user)
    audit_service.log_action(db, "policy.deploy", user, "policy", policy.id,
                             {"deployment_status": old}, {"deployment_status": new_status})
    db.refresh(policy)
    return policy


def _queue_policy_refresh(db: Session, policy: Policy, user: User) -> int:
    """Ask targeted online endpoints to re-pull policies on next check-in."""
    ids = resolve_target_endpoint_ids(db, policy)
    existing = {eid for (eid,) in db.query(AgentCommand.endpoint_id).filter(
        AgentCommand.endpoint_id.in_(ids or [-1]), AgentCommand.command_type == "refresh_policies",
        AgentCommand.status == "pending")}
    for eid in ids - existing:
        db.add(AgentCommand(endpoint_id=eid, command_type="refresh_policies",
                            parameters={"policy_id": policy.policy_id, "version": policy.version}, created_by=user.id))
    return len(ids)


# ---------- Assignments ----------

def _target_name(db: Session, a: PolicyAssignment) -> Optional[str]:
    if a.target_type == "all":
        return "All endpoints"
    if a.target_type == "endpoint":
        e = db.get(Endpoint, a.target_id)
        return e.computer_name if e else None
    if a.target_type == "group":
        g = db.get(EndpointGroup, a.target_id)
        return g.name if g else None
    if a.target_type == "department":
        d = db.get(Department, a.target_id)
        return d.name if d else None
    return None


def assignment_out(db: Session, a: PolicyAssignment) -> dict:
    return {"id": a.id, "policy_id": a.policy_id, "target_type": a.target_type, "target_id": a.target_id,
            "target_name": _target_name(db, a), "is_exclusion": a.is_exclusion, "assigned_at": a.assigned_at}


def add_assignment(db: Session, policy: Policy, data: PolicyAssignmentCreate, user: User) -> PolicyAssignment:
    if data.target_type != "all" and data.target_id is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "target_id is required")
    model = {"endpoint": Endpoint, "group": EndpointGroup, "department": Department}.get(data.target_type)
    if model and not db.get(model, data.target_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"{data.target_type} {data.target_id} not found")
    dup = db.query(PolicyAssignment).filter_by(policy_id=policy.id, target_type=data.target_type,
                                               target_id=data.target_id if data.target_type != "all" else None,
                                               is_exclusion=data.is_exclusion).first()
    if dup:
        raise HTTPException(status.HTTP_409_CONFLICT, "Assignment already exists")
    a = PolicyAssignment(policy_id=policy.id, target_type=data.target_type,
                         target_id=data.target_id if data.target_type != "all" else None,
                         is_exclusion=data.is_exclusion, assigned_by=user.id)
    db.add(a)
    db.flush()
    if policy.deployment_status in LIVE_STATUSES:
        _queue_policy_refresh(db, policy, user)
    audit_service.log_action(db, "policy.assign", user, "policy", policy.id, new_value=assignment_out(db, a))
    db.refresh(a)
    return a


def remove_assignment(db: Session, policy: Policy, assignment_id: int, user: User) -> None:
    a = db.query(PolicyAssignment).filter_by(id=assignment_id, policy_id=policy.id).first()
    if not a:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Assignment not found")
    before = assignment_out(db, a)
    db.delete(a)
    audit_service.log_action(db, "policy.unassign", user, "policy", policy.id, previous_value=before)


def _endpoint_ids_for(db: Session, target_type: str, target_id: Optional[int]) -> Set[int]:
    active = db.query(Endpoint.id).filter(Endpoint.status != "decommissioned")
    if target_type == "all":
        return {i for (i,) in active}
    if target_type == "endpoint":
        return {i for (i,) in active.filter(Endpoint.id == target_id)}
    if target_type == "department":
        return {i for (i,) in active.filter(Endpoint.department_id == target_id)}
    if target_type == "group":
        return {i for (i,) in active.join(EndpointGroupMember, EndpointGroupMember.endpoint_id == Endpoint.id)
                .filter(EndpointGroupMember.group_id == target_id)}
    return set()


def _assignment_is_live(db: Session, policy: Policy, a: PolicyAssignment) -> bool:
    """Deployed policies hit every target; testing/pilot only reach pilot groups or individual endpoints."""
    if policy.deployment_status == "deployed":
        return True
    if a.target_type == "endpoint":
        return True
    if a.target_type == "group":
        g = db.get(EndpointGroup, a.target_id)
        return bool(g and g.group_type == "pilot")
    return False


def resolve_target_endpoint_ids(db: Session, policy: Policy, live_only: bool = True) -> Set[int]:
    included: Set[int] = set()
    excluded: Set[int] = set()
    for a in policy.assignments:
        if a.is_exclusion:
            excluded |= _endpoint_ids_for(db, a.target_type, a.target_id)
        elif not live_only or _assignment_is_live(db, policy, a):
            included |= _endpoint_ids_for(db, a.target_type, a.target_id)
    return included - excluded


def _approved_exception_policy_ids(db: Session, endpoint_id: int) -> Set[int]:
    now = datetime.utcnow()
    return {pid for (pid,) in db.query(PolicyException.policy_id).filter(
        PolicyException.endpoint_id == endpoint_id, PolicyException.status == "approved",
        (PolicyException.expires_at.is_(None)) | (PolicyException.expires_at > now))}


def effective_policies_for_endpoint(db: Session, endpoint: Endpoint) -> List[Policy]:
    group_ids = {gid for (gid,) in db.query(EndpointGroupMember.group_id)
                 .filter(EndpointGroupMember.endpoint_id == endpoint.id)}
    exempt = _approved_exception_policy_ids(db, endpoint.id)

    def matches(a: PolicyAssignment) -> bool:
        return (a.target_type == "all"
                or (a.target_type == "endpoint" and a.target_id == endpoint.id)
                or (a.target_type == "department" and a.target_id == endpoint.department_id)
                or (a.target_type == "group" and a.target_id in group_ids))

    candidates = (db.query(Policy)
                  .filter(Policy.is_enabled == True, Policy.deployment_status.in_(LIVE_STATUSES))
                  .order_by(Policy.priority.asc()).all())
    result = []
    for p in candidates:
        if p.id in exempt:
            continue
        if any(a.is_exclusion and matches(a) for a in p.assignments):
            continue
        if any(not a.is_exclusion and matches(a) and _assignment_is_live(db, p, a) for a in p.assignments):
            result.append(p)
    return result


def policy_to_agent_payload(p: Policy) -> dict:
    return {"policy_id": p.policy_id, "id": p.id, "name": p.name, "category": p.category, "version": p.version,
            "priority": p.priority, "enforcement_mode": p.enforcement_mode, "settings": p.settings or {},
            "compliance_rules": p.compliance_rules or {}}


# ---------- Results & violations ----------

def latest_results_query(db: Session):
    latest = (db.query(func.max(PolicyResult.id).label("rid"))
              .group_by(PolicyResult.policy_id, PolicyResult.endpoint_id).subquery())
    return db.query(PolicyResult).join(latest, PolicyResult.id == latest.c.rid)


def result_out(r: PolicyResult) -> dict:
    return {"id": r.id, "policy_id": r.policy_id, "endpoint_id": r.endpoint_id,
            "computer_name": r.endpoint.computer_name if r.endpoint else None,
            "policy_name": r.policy.name if r.policy else None,
            "category": r.policy.category if r.policy else None,
            "is_compliant": r.is_compliant, "compliance_details": r.compliance_details,
            "checked_at": r.checked_at, "enforcement_status": r.enforcement_status,
            "enforcement_message": r.enforcement_message, "previous_value": r.previous_value,
            "current_value": r.current_value}


def policy_stats(db: Session, policy: Policy) -> dict:
    rows = latest_results_query(db).filter(PolicyResult.policy_id == policy.id).all()
    return {
        "compliant_count": sum(1 for r in rows if r.is_compliant),
        "non_compliant_count": sum(1 for r in rows if not r.is_compliant),
        "target_endpoint_count": len(resolve_target_endpoint_ids(db, policy)),
    }


def violation_summary(db: Session, limit: int = 10) -> List[dict]:
    latest = (db.query(func.max(PolicyResult.id).label("rid"))
              .group_by(PolicyResult.policy_id, PolicyResult.endpoint_id).subquery())
    rows = (db.query(Policy.id, Policy.name, Policy.category, func.count(PolicyResult.id))
            .join(PolicyResult, PolicyResult.policy_id == Policy.id)
            .join(latest, PolicyResult.id == latest.c.rid)
            .filter(PolicyResult.is_compliant == False, Policy.is_enabled == True)
            .group_by(Policy.id, Policy.name, Policy.category)
            .order_by(func.count(PolicyResult.id).desc()).limit(limit).all())
    return [{"policy_id": pid, "policy_name": name, "category": cat, "violations": cnt}
            for pid, name, cat, cnt in rows]


# ---------- Exceptions ----------

def request_exception(db: Session, policy: Policy, endpoint_id: int, reason: str,
                      expires_at: Optional[datetime], user: User) -> PolicyException:
    if not db.get(Endpoint, endpoint_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Endpoint not found")
    exc = PolicyException(policy_id=policy.id, endpoint_id=endpoint_id, reason=reason, expires_at=expires_at)
    db.add(exc)
    db.flush()
    audit_service.log_action(db, "policy.exception.request", user, "policy_exception", exc.id,
                             new_value={"policy_id": policy.id, "endpoint_id": endpoint_id, "reason": reason})
    db.refresh(exc)
    return exc


def decide_exception(db: Session, exc: PolicyException, approve: bool, user: User) -> PolicyException:
    if exc.status != "pending":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Exception already {exc.status}")
    exc.status = "approved" if approve else "rejected"
    exc.approved_by = user.id
    if approve:
        db.add(AgentCommand(endpoint_id=exc.endpoint_id, command_type="refresh_policies",
                            parameters={"reason": "exception_approved"}, created_by=user.id))
    audit_service.log_action(db, f"policy.exception.{exc.status}", user, "policy_exception", exc.id,
                             {"status": "pending"}, {"status": exc.status})
    db.refresh(exc)
    return exc


def expire_exceptions(db: Session) -> int:
    n = (db.query(PolicyException)
         .filter(PolicyException.status == "approved", PolicyException.expires_at.isnot(None),
                 PolicyException.expires_at <= datetime.utcnow())
         .update({PolicyException.status: "expired"}, synchronize_session=False))
    db.commit()
    return n
