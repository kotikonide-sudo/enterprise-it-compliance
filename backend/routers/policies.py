from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from database import get_db
from dependencies import Pagination, require_permission
from models.policy import PolicyException, PolicyResult
from models.user import User
from schemas.common import MessageResponse, PaginatedResponse
from schemas.policy import (PolicyAssignmentCreate, PolicyAssignmentOut, PolicyCreate, PolicyDeployRequest,
                            PolicyDetailOut, PolicyExceptionCreate, PolicyExceptionDecision, PolicyExceptionOut,
                            PolicyOut, PolicyResultOut, PolicyUpdate)
from services import policy_service
from utils.helpers import paginate

router = APIRouter(prefix="/api/policies", tags=["policies"])
read = require_permission("policies", "read")
write = require_permission("policies", "write")


@router.get("", response_model=PaginatedResponse[PolicyOut])
def list_policies(p: Pagination = Depends(), category: Optional[str] = None, deployment_status: Optional[str] = None,
                  search: Optional[str] = None, is_enabled: Optional[bool] = None,
                  db: Session = Depends(get_db), _: User = Depends(read)):
    return paginate(policy_service.list_policies(db, category, deployment_status, search, is_enabled),
                    p.page, p.page_size)


@router.get("/templates")
def templates(_: User = Depends(read)):
    return policy_service.POLICY_TEMPLATES


@router.get("/violations", response_model=PaginatedResponse[PolicyResultOut])
def violations(p: Pagination = Depends(), category: Optional[str] = None, endpoint_id: Optional[int] = None,
               db: Session = Depends(get_db), _: User = Depends(read)):
    from models.policy import Policy
    q = policy_service.latest_results_query(db).filter(PolicyResult.is_compliant == False)
    if category:
        q = q.join(Policy, Policy.id == PolicyResult.policy_id).filter(Policy.category == category)
    if endpoint_id:
        q = q.filter(PolicyResult.endpoint_id == endpoint_id)
    return paginate(q.order_by(PolicyResult.checked_at.desc()), p.page, p.page_size, policy_service.result_out)


@router.get("/violations/summary")
def violation_summary(limit: int = 10, db: Session = Depends(get_db), _: User = Depends(read)):
    return policy_service.violation_summary(db, limit)


@router.get("/exceptions", response_model=List[PolicyExceptionOut])
def list_exceptions(status: Optional[str] = None, db: Session = Depends(get_db), _: User = Depends(read)):
    q = db.query(PolicyException)
    if status:
        q = q.filter(PolicyException.status == status)
    return q.order_by(PolicyException.created_at.desc()).limit(500).all()


@router.post("/exceptions/{exception_id}/decision", response_model=PolicyExceptionOut)
def decide_exception(exception_id: int, body: PolicyExceptionDecision, db: Session = Depends(get_db),
                     user: User = Depends(write)):
    exc = db.get(PolicyException, exception_id)
    if not exc:
        raise HTTPException(404, "Exception not found")
    return policy_service.decide_exception(db, exc, body.approve, user)


@router.post("", response_model=PolicyOut, status_code=201)
def create_policy(body: PolicyCreate, db: Session = Depends(get_db), user: User = Depends(write)):
    return policy_service.create_policy(db, body, user)


@router.get("/{policy_id}", response_model=PolicyDetailOut)
def get_policy(policy_id: int, db: Session = Depends(get_db), _: User = Depends(read)):
    policy = policy_service.get_policy(db, policy_id)
    out = PolicyOut.model_validate(policy).model_dump()
    out["assignments"] = [policy_service.assignment_out(db, a) for a in policy.assignments]
    out.update(policy_service.policy_stats(db, policy))
    return out


@router.put("/{policy_id}", response_model=PolicyOut)
def update_policy(policy_id: int, body: PolicyUpdate, db: Session = Depends(get_db), user: User = Depends(write)):
    return policy_service.update_policy(db, policy_service.get_policy(db, policy_id), body, user)


@router.delete("/{policy_id}", response_model=MessageResponse)
def delete_policy(policy_id: int, db: Session = Depends(get_db), user: User = Depends(write)):
    policy_service.delete_policy(db, policy_service.get_policy(db, policy_id), user)
    return {"message": "Policy deleted"}


@router.post("/{policy_id}/clone", response_model=PolicyOut, status_code=201)
def clone_policy(policy_id: int, db: Session = Depends(get_db), user: User = Depends(write)):
    return policy_service.clone_policy(db, policy_service.get_policy(db, policy_id), user)


@router.post("/{policy_id}/deploy", response_model=PolicyOut)
def deploy_policy(policy_id: int, body: PolicyDeployRequest, db: Session = Depends(get_db),
                  user: User = Depends(write)):
    return policy_service.set_deployment_status(db, policy_service.get_policy(db, policy_id),
                                                body.deployment_status, user)


@router.get("/{policy_id}/assignments", response_model=List[PolicyAssignmentOut])
def list_assignments(policy_id: int, db: Session = Depends(get_db), _: User = Depends(read)):
    policy = policy_service.get_policy(db, policy_id)
    return [policy_service.assignment_out(db, a) for a in policy.assignments]


@router.post("/{policy_id}/assignments", response_model=PolicyAssignmentOut, status_code=201)
def add_assignment(policy_id: int, body: PolicyAssignmentCreate, db: Session = Depends(get_db),
                   user: User = Depends(write)):
    a = policy_service.add_assignment(db, policy_service.get_policy(db, policy_id), body, user)
    return policy_service.assignment_out(db, a)


@router.delete("/{policy_id}/assignments/{assignment_id}", response_model=MessageResponse)
def remove_assignment(policy_id: int, assignment_id: int, db: Session = Depends(get_db),
                      user: User = Depends(write)):
    policy_service.remove_assignment(db, policy_service.get_policy(db, policy_id), assignment_id, user)
    return {"message": "Assignment removed"}


@router.get("/{policy_id}/targets")
def target_endpoints(policy_id: int, db: Session = Depends(get_db), _: User = Depends(read)):
    from models.endpoint import Endpoint
    ids = policy_service.resolve_target_endpoint_ids(db, policy_service.get_policy(db, policy_id))
    rows = db.query(Endpoint.id, Endpoint.computer_name, Endpoint.status).filter(Endpoint.id.in_(ids or [-1])).all()
    return [{"id": i, "computer_name": n, "status": s} for i, n, s in rows]


@router.get("/{policy_id}/results", response_model=PaginatedResponse[PolicyResultOut])
def policy_results(policy_id: int, p: Pagination = Depends(), is_compliant: Optional[bool] = None,
                   db: Session = Depends(get_db), _: User = Depends(read)):
    policy_service.get_policy(db, policy_id)
    q = policy_service.latest_results_query(db).filter(PolicyResult.policy_id == policy_id)
    if is_compliant is not None:
        q = q.filter(PolicyResult.is_compliant == is_compliant)
    return paginate(q.order_by(PolicyResult.checked_at.desc()), p.page, p.page_size, policy_service.result_out)


@router.post("/{policy_id}/exceptions", response_model=PolicyExceptionOut, status_code=201)
def request_exception(policy_id: int, body: PolicyExceptionCreate, db: Session = Depends(get_db),
                      user: User = Depends(read)):
    """Any user who can see policies may request an exception; approval needs policies.write."""
    return policy_service.request_exception(db, policy_service.get_policy(db, policy_id), body.endpoint_id,
                                            body.reason, body.expires_at, user)
