from typing import List, Optional
from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session
from models.endpoint import Endpoint
from models.group import EndpointGroup, EndpointGroupMember
from models.policy import PolicyAssignment
from models.settings import Department
from models.user import User
from schemas.group import DepartmentCreate, DepartmentUpdate, GroupCreate, GroupUpdate
from services import audit_service
from utils.helpers import model_to_dict, to_float


def get_group(db: Session, group_id: int) -> EndpointGroup:
    g = db.get(EndpointGroup, group_id)
    if not g:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Group not found")
    return g


def group_out(db: Session, g: EndpointGroup) -> dict:
    count, avg = (db.query(func.count(Endpoint.id), func.avg(Endpoint.compliance_score))
                  .join(EndpointGroupMember, EndpointGroupMember.endpoint_id == Endpoint.id)
                  .filter(EndpointGroupMember.group_id == g.id, Endpoint.status != "decommissioned").one())
    d = model_to_dict(g)
    d.update(created_at=g.created_at, member_count=count or 0, average_compliance=round(to_float(avg), 2))
    return d


def list_groups(db: Session, group_type: Optional[str] = None, search: Optional[str] = None):
    q = db.query(EndpointGroup)
    if group_type:
        q = q.filter(EndpointGroup.group_type == group_type)
    if search:
        q = q.filter(EndpointGroup.name.like(f"%{search}%"))
    return q.order_by(EndpointGroup.name).all()


def _check_endpoints(db: Session, ids: List[int]) -> List[int]:
    found = {i for (i,) in db.query(Endpoint.id).filter(Endpoint.id.in_(ids or [-1]))}
    missing = set(ids) - found
    if missing:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Endpoints not found: {sorted(missing)}")
    return list(found)


def create_group(db: Session, data: GroupCreate, user: User) -> EndpointGroup:
    if db.query(EndpointGroup).filter(EndpointGroup.name == data.name).first():
        raise HTTPException(status.HTTP_409_CONFLICT, "Group name already exists")
    ids = _check_endpoints(db, data.endpoint_ids) if data.endpoint_ids else []
    g = EndpointGroup(**data.model_dump(exclude={"endpoint_ids"}), created_by=user.id)
    db.add(g)
    db.flush()
    for eid in ids:
        db.add(EndpointGroupMember(group_id=g.id, endpoint_id=eid, added_by=user.id))
    audit_service.log_action(db, "group.create", user, "group", g.id, new_value={**data.model_dump()})
    db.refresh(g)
    return g


def update_group(db: Session, g: EndpointGroup, data: GroupUpdate, user: User) -> EndpointGroup:
    before = model_to_dict(g)
    changes = data.model_dump(exclude_unset=True)
    if changes.get("name") and db.query(EndpointGroup).filter(EndpointGroup.name == changes["name"],
                                                              EndpointGroup.id != g.id).first():
        raise HTTPException(status.HTTP_409_CONFLICT, "Group name already exists")
    for k, v in changes.items():
        setattr(g, k, v)
    audit_service.log_action(db, "group.update", user, "group", g.id, before, model_to_dict(g))
    db.refresh(g)
    return g


def delete_group(db: Session, g: EndpointGroup, user: User) -> None:
    if db.query(PolicyAssignment).filter(PolicyAssignment.target_type == "group",
                                         PolicyAssignment.target_id == g.id).count():
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Group is targeted by policy assignments; remove them first")
    before = model_to_dict(g)
    db.delete(g)
    audit_service.log_action(db, "group.delete", user, "group", before["id"], previous_value=before)


def members(db: Session, g: EndpointGroup):
    return (db.query(Endpoint).join(EndpointGroupMember, EndpointGroupMember.endpoint_id == Endpoint.id)
            .filter(EndpointGroupMember.group_id == g.id).order_by(Endpoint.computer_name))


def add_members(db: Session, g: EndpointGroup, ids: List[int], user: User) -> int:
    ids = _check_endpoints(db, ids)
    existing = {e for (e,) in db.query(EndpointGroupMember.endpoint_id).filter(EndpointGroupMember.group_id == g.id)}
    new = [i for i in ids if i not in existing]
    for eid in new:
        db.add(EndpointGroupMember(group_id=g.id, endpoint_id=eid, added_by=user.id))
    audit_service.log_action(db, "group.members.add", user, "group", g.id, new_value={"endpoint_ids": new})
    return len(new)


def remove_members(db: Session, g: EndpointGroup, ids: List[int], user: User) -> int:
    n = (db.query(EndpointGroupMember)
         .filter(EndpointGroupMember.group_id == g.id, EndpointGroupMember.endpoint_id.in_(ids))
         .delete(synchronize_session=False))
    audit_service.log_action(db, "group.members.remove", user, "group", g.id, previous_value={"endpoint_ids": ids})
    return n


# ---------- Departments ----------

def list_departments(db: Session, include_inactive: bool = False) -> List[dict]:
    q = db.query(Department, func.count(Endpoint.id)) \
        .outerjoin(Endpoint, (Endpoint.department_id == Department.id) & (Endpoint.status != "decommissioned"))
    if not include_inactive:
        q = q.filter(Department.is_active == True)
    rows = q.group_by(Department.id).order_by(Department.name).all()
    out = []
    for d, cnt in rows:
        item = model_to_dict(d)
        item.update(created_at=d.created_at, endpoint_count=cnt)
        out.append(item)
    return out


def get_department(db: Session, dep_id: int) -> Department:
    d = db.get(Department, dep_id)
    if not d:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Department not found")
    return d


def _check_parent(db: Session, dep_id: Optional[int], parent_id: Optional[int]) -> None:
    seen = set()
    while parent_id is not None:
        if parent_id == dep_id or parent_id in seen:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Department hierarchy cannot contain cycles")
        seen.add(parent_id)
        parent = db.get(Department, parent_id)
        if not parent:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Parent department not found")
        parent_id = parent.parent_id


def create_department(db: Session, data: DepartmentCreate, user: User) -> Department:
    if db.query(Department).filter(Department.name == data.name).first():
        raise HTTPException(status.HTTP_409_CONFLICT, "Department already exists")
    _check_parent(db, None, data.parent_id)
    d = Department(**data.model_dump())
    db.add(d)
    db.flush()
    audit_service.log_action(db, "department.create", user, "department", d.id, new_value=data.model_dump())
    db.refresh(d)
    return d


def update_department(db: Session, d: Department, data: DepartmentUpdate, user: User) -> Department:
    before = model_to_dict(d)
    changes = data.model_dump(exclude_unset=True)
    if "parent_id" in changes:
        _check_parent(db, d.id, changes["parent_id"])
    for k, v in changes.items():
        setattr(d, k, v)
    audit_service.log_action(db, "department.update", user, "department", d.id, before, model_to_dict(d))
    db.refresh(d)
    return d


def delete_department(db: Session, d: Department, user: User) -> None:
    if db.query(Endpoint).filter(Endpoint.department_id == d.id, Endpoint.status != "decommissioned").count():
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Department still has endpoints; reassign them first")
    d.is_active = False
    audit_service.log_action(db, "department.deactivate", user, "department", d.id)
