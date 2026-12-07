from datetime import datetime
from typing import List, Literal, Optional
from pydantic import BaseModel, EmailStr, Field
from schemas.common import ORMModel


class GroupBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    description: Optional[str] = None
    group_type: Literal['department', 'pilot', 'production', 'custom'] = 'custom'
    is_active: bool = True


class GroupCreate(GroupBase):
    endpoint_ids: List[int] = Field(default_factory=list)


class GroupUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    group_type: Optional[Literal['department', 'pilot', 'production', 'custom']] = None
    is_active: Optional[bool] = None


class GroupOut(ORMModel, GroupBase):
    id: int
    created_by: Optional[int] = None
    created_at: Optional[datetime] = None
    member_count: int = 0
    average_compliance: float = 0


class GroupMembersRequest(BaseModel):
    endpoint_ids: List[int] = Field(..., min_length=1)


class DepartmentBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    description: Optional[str] = None
    manager_name: Optional[str] = None
    manager_email: Optional[EmailStr] = None
    parent_id: Optional[int] = None
    is_active: bool = True


class DepartmentCreate(DepartmentBase):
    pass


class DepartmentUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    manager_name: Optional[str] = None
    manager_email: Optional[EmailStr] = None
    parent_id: Optional[int] = None
    is_active: Optional[bool] = None


class DepartmentOut(ORMModel):
    id: int
    name: str
    description: Optional[str] = None
    manager_name: Optional[str] = None
    manager_email: Optional[str] = None
    parent_id: Optional[int] = None
    is_active: bool
    created_at: Optional[datetime] = None
    endpoint_count: int = 0
