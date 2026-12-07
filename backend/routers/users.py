from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from database import get_db
from dependencies import Pagination, require_permission
from models.user import Role, User
from schemas.common import MessageResponse, PaginatedResponse
from schemas.user import PasswordReset, RoleCreate, RoleOut, RoleUpdate, UserCreate, UserOut, UserUpdate
from services import auth_service
from utils.helpers import paginate

router = APIRouter(prefix="/api", tags=["users"])
read = require_permission("users", "read")
write = require_permission("users", "write")

# Resources the permission matrix UI can toggle
PERMISSION_RESOURCES = ["endpoints", "policies", "compliance", "updates", "patches", "antivirus", "firewall", "usb",
                        "software", "security", "groups", "alerts", "reports", "audit", "integrations", "users",
                        "settings"]


@router.get("/users", response_model=PaginatedResponse[UserOut])
def list_users(p: Pagination = Depends(), search: Optional[str] = None, role_id: Optional[int] = None,
               is_active: Optional[bool] = None, db: Session = Depends(get_db), _: User = Depends(read)):
    return paginate(auth_service.list_users(db, search, role_id, is_active), p.page, p.page_size)


@router.post("/users", response_model=UserOut, status_code=201)
def create_user(body: UserCreate, db: Session = Depends(get_db), actor: User = Depends(write)):
    return auth_service.create_user(db, body, actor)


@router.get("/users/{user_id}", response_model=UserOut)
def get_user(user_id: int, db: Session = Depends(get_db), _: User = Depends(read)):
    return auth_service.get_user(db, user_id)


@router.put("/users/{user_id}", response_model=UserOut)
def update_user(user_id: int, body: UserUpdate, db: Session = Depends(get_db), actor: User = Depends(write)):
    return auth_service.update_user(db, auth_service.get_user(db, user_id), body, actor)


@router.delete("/users/{user_id}", response_model=MessageResponse)
def delete_user(user_id: int, db: Session = Depends(get_db), actor: User = Depends(write)):
    auth_service.delete_user(db, auth_service.get_user(db, user_id), actor)
    return {"message": "User deactivated"}


@router.post("/users/{user_id}/reset-password", response_model=MessageResponse)
def reset_password(user_id: int, body: PasswordReset, db: Session = Depends(get_db), actor: User = Depends(write)):
    auth_service.admin_reset_password(db, auth_service.get_user(db, user_id), body.new_password, actor)
    return {"message": "Password reset"}


@router.post("/users/{user_id}/unlock", response_model=MessageResponse)
def unlock(user_id: int, db: Session = Depends(get_db), actor: User = Depends(write)):
    auth_service.unlock_user(db, auth_service.get_user(db, user_id), actor)
    return {"message": "User unlocked"}


@router.get("/roles", response_model=List[RoleOut])
def list_roles(db: Session = Depends(get_db), _: User = Depends(read)):
    return db.query(Role).order_by(Role.id).all()


@router.get("/roles/resources")
def permission_resources(_: User = Depends(read)):
    return PERMISSION_RESOURCES


@router.post("/roles", response_model=RoleOut, status_code=201)
def create_role(body: RoleCreate, db: Session = Depends(get_db), actor: User = Depends(write)):
    return auth_service.create_role(db, body, actor)


def _role(db: Session, role_id: int) -> Role:
    r = db.get(Role, role_id)
    if not r:
        raise HTTPException(404, "Role not found")
    return r


@router.put("/roles/{role_id}", response_model=RoleOut)
def update_role(role_id: int, body: RoleUpdate, db: Session = Depends(get_db), actor: User = Depends(write)):
    return auth_service.update_role(db, _role(db, role_id), body, actor)


@router.delete("/roles/{role_id}", response_model=MessageResponse)
def delete_role(role_id: int, db: Session = Depends(get_db), actor: User = Depends(write)):
    auth_service.delete_role(db, _role(db, role_id), actor)
    return {"message": "Role deleted"}
