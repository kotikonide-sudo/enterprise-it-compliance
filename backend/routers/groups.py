from typing import List, Optional
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from database import get_db
from dependencies import Pagination, require_permission
from models.user import User
from schemas.common import MessageResponse, PaginatedResponse
from schemas.endpoint import EndpointOut
from schemas.group import (DepartmentCreate, DepartmentOut, DepartmentUpdate, GroupCreate, GroupMembersRequest,
                           GroupOut, GroupUpdate)
from services import group_service
from utils.helpers import paginate

router = APIRouter(prefix="/api", tags=["groups"])
read = require_permission("groups", "read")
write = require_permission("groups", "write")


@router.get("/groups", response_model=List[GroupOut])
def list_groups(group_type: Optional[str] = None, search: Optional[str] = None, db: Session = Depends(get_db),
                _: User = Depends(read)):
    return [group_service.group_out(db, g) for g in group_service.list_groups(db, group_type, search)]


@router.post("/groups", response_model=GroupOut, status_code=201)
def create_group(body: GroupCreate, db: Session = Depends(get_db), user: User = Depends(write)):
    return group_service.group_out(db, group_service.create_group(db, body, user))


@router.get("/groups/{group_id}", response_model=GroupOut)
def get_group(group_id: int, db: Session = Depends(get_db), _: User = Depends(read)):
    return group_service.group_out(db, group_service.get_group(db, group_id))


@router.put("/groups/{group_id}", response_model=GroupOut)
def update_group(group_id: int, body: GroupUpdate, db: Session = Depends(get_db), user: User = Depends(write)):
    g = group_service.update_group(db, group_service.get_group(db, group_id), body, user)
    return group_service.group_out(db, g)


@router.delete("/groups/{group_id}", response_model=MessageResponse)
def delete_group(group_id: int, db: Session = Depends(get_db), user: User = Depends(write)):
    group_service.delete_group(db, group_service.get_group(db, group_id), user)
    return {"message": "Group deleted"}


@router.get("/groups/{group_id}/members", response_model=PaginatedResponse[EndpointOut])
def members(group_id: int, p: Pagination = Depends(), db: Session = Depends(get_db), _: User = Depends(read)):
    return paginate(group_service.members(db, group_service.get_group(db, group_id)), p.page, p.page_size)


@router.post("/groups/{group_id}/members", response_model=MessageResponse)
def add_members(group_id: int, body: GroupMembersRequest, db: Session = Depends(get_db),
                user: User = Depends(write)):
    n = group_service.add_members(db, group_service.get_group(db, group_id), body.endpoint_ids, user)
    return {"message": f"Added {n} endpoint(s)"}


@router.delete("/groups/{group_id}/members", response_model=MessageResponse)
def remove_members(group_id: int, body: GroupMembersRequest, db: Session = Depends(get_db),
                   user: User = Depends(write)):
    n = group_service.remove_members(db, group_service.get_group(db, group_id), body.endpoint_ids, user)
    return {"message": f"Removed {n} endpoint(s)"}


# Departments are readable by anyone who can see endpoints (used for filters)
@router.get("/departments", response_model=List[DepartmentOut])
def list_departments(include_inactive: bool = False, db: Session = Depends(get_db),
                     _: User = Depends(require_permission("endpoints", "read"))):
    return group_service.list_departments(db, include_inactive)


@router.post("/departments", response_model=DepartmentOut, status_code=201)
def create_department(body: DepartmentCreate, db: Session = Depends(get_db), user: User = Depends(write)):
    return group_service.create_department(db, body, user)


@router.put("/departments/{dep_id}", response_model=DepartmentOut)
def update_department(dep_id: int, body: DepartmentUpdate, db: Session = Depends(get_db),
                      user: User = Depends(write)):
    return group_service.update_department(db, group_service.get_department(db, dep_id), body, user)


@router.delete("/departments/{dep_id}", response_model=MessageResponse)
def delete_department(dep_id: int, db: Session = Depends(get_db), user: User = Depends(write)):
    group_service.delete_department(db, group_service.get_department(db, dep_id), user)
    return {"message": "Department deactivated"}
