from datetime import datetime, timedelta
from typing import Optional
import pyotp
from fastapi import HTTPException, status
from sqlalchemy.orm import Session
from config import settings
from models.user import Role, User
from schemas.user import RoleCreate, RoleUpdate, UserCreate, UserUpdate
from security import (create_access_token, create_refresh_token, decode_token, get_password_hash,
                      verify_password)
from services import audit_service, settings_service
from utils.encryption import decrypt_value, encrypt_value
from utils.helpers import model_to_dict

USER_AUDIT_EXCLUDE = {"password_hash", "mfa_secret"}
# Compared against when the username doesn't exist, so timing doesn't leak valid usernames
_DUMMY_HASH = get_password_hash("timing-equalisation-placeholder")


def _pw_stamp(user: User) -> int:
    return int(user.password_changed_at.timestamp()) if user.password_changed_at else 0


def _issue_tokens(user: User) -> dict:
    return {
        "access_token": create_access_token({"sub": str(user.id), "role": user.role.name}),
        "refresh_token": create_refresh_token({"sub": str(user.id), "pwd": _pw_stamp(user)}),
        "token_type": "bearer",
        "expires_in": settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        "user": user,
    }


def authenticate(db: Session, username: str, password: str, mfa_code: Optional[str]) -> dict:
    user = db.query(User).filter(User.username == username).first()
    generic = HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid username or password")

    if user is None:
        verify_password(password, _DUMMY_HASH)
        audit_service.log_action(db, "auth.login", None, "user", None, result="failure",
                                 username=username, details="Unknown username")
        raise generic

    now = datetime.utcnow()
    if user.locked_until and user.locked_until > now:
        audit_service.log_action(db, "auth.login", user, "user", user.id, result="failure", details="Account locked")
        raise HTTPException(status.HTTP_423_LOCKED,
                            f"Account locked until {user.locked_until:%Y-%m-%d %H:%M} UTC")
    if not user.is_active:
        audit_service.log_action(db, "auth.login", user, "user", user.id, result="failure", details="Inactive user")
        raise generic

    if not verify_password(password, user.password_hash):
        user.failed_login_attempts = (user.failed_login_attempts or 0) + 1
        max_attempts = settings_service.get_int(db, "max_failed_logins")
        detail = f"Bad password (attempt {user.failed_login_attempts}/{max_attempts})"
        if user.failed_login_attempts >= max_attempts:
            user.locked_until = now + timedelta(minutes=settings_service.get_int(db, "lockout_duration_minutes"))
            user.failed_login_attempts = 0
            detail += "; account locked"
        audit_service.log_action(db, "auth.login", user, "user", user.id, result="failure", details=detail)
        raise generic

    if user.mfa_enabled:
        if not mfa_code:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "MFA code required",
                                headers={"X-MFA-Required": "true"})
        if not pyotp.TOTP(decrypt_value(user.mfa_secret)).verify(mfa_code, valid_window=1):
            audit_service.log_action(db, "auth.login", user, "user", user.id, result="failure", details="Bad MFA code")
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid MFA code")

    user.failed_login_attempts = 0
    user.locked_until = None
    user.last_login = now
    audit_service.log_action(db, "auth.login", user, "user", user.id)
    db.refresh(user)
    return _issue_tokens(user)


def refresh(db: Session, refresh_token: str) -> dict:
    payload = decode_token(refresh_token)
    if not payload or payload.get("type") != "refresh":
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid refresh token")
    user = db.query(User).filter(User.id == int(payload["sub"]), User.is_active == True).first()
    if not user:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "User not found or inactive")
    # Refresh tokens issued before the last password change are revoked
    if payload.get("pwd") != _pw_stamp(user):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session expired, please sign in again")
    return _issue_tokens(user)


def change_password(db: Session, user: User, current: str, new: str) -> None:
    if not verify_password(current, user.password_hash):
        audit_service.log_action(db, "auth.password_change", user, "user", user.id, result="failure")
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Current password is incorrect")
    if verify_password(new, user.password_hash):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "New password must differ from the current one")
    user.password_hash = get_password_hash(new)
    user.password_changed_at = datetime.utcnow()
    audit_service.log_action(db, "auth.password_change", user, "user", user.id)


def mfa_setup(db: Session, user: User) -> dict:
    secret = pyotp.random_base32()
    user.mfa_secret = encrypt_value(secret)
    user.mfa_enabled = False  # enabled only after a code is verified
    db.commit()
    uri = pyotp.TOTP(secret).provisioning_uri(name=user.email, issuer_name="IT Compliance")
    return {"secret": secret, "provisioning_uri": uri}


def mfa_enable(db: Session, user: User, code: str) -> None:
    if not user.mfa_secret or not pyotp.TOTP(decrypt_value(user.mfa_secret)).verify(code, valid_window=1):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid MFA code")
    user.mfa_enabled = True
    audit_service.log_action(db, "auth.mfa_enable", user, "user", user.id)


def mfa_disable(db: Session, user: User, code: str) -> None:
    if not user.mfa_enabled or not pyotp.TOTP(decrypt_value(user.mfa_secret)).verify(code, valid_window=1):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid MFA code")
    user.mfa_enabled = False
    user.mfa_secret = None
    audit_service.log_action(db, "auth.mfa_disable", user, "user", user.id)


# ---------- User management ----------

def get_user(db: Session, user_id: int) -> User:
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    return user


def list_users(db: Session, search: Optional[str] = None, role_id: Optional[int] = None,
               is_active: Optional[bool] = None):
    q = db.query(User)
    if search:
        like = f"%{search}%"
        q = q.filter((User.username.like(like)) | (User.full_name.like(like)) | (User.email.like(like)))
    if role_id:
        q = q.filter(User.role_id == role_id)
    if is_active is not None:
        q = q.filter(User.is_active == is_active)
    return q.order_by(User.username)


def create_user(db: Session, data: UserCreate, actor: User) -> User:
    if db.query(User).filter((User.username == data.username) | (User.email == data.email)).first():
        raise HTTPException(status.HTTP_409_CONFLICT, "Username or email already exists")
    if not db.get(Role, data.role_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Role not found")
    user = User(**data.model_dump(exclude={"password"}), password_hash=get_password_hash(data.password))
    db.add(user)
    db.flush()
    audit_service.log_action(db, "user.create", actor, "user", user.id,
                             new_value=model_to_dict(user, USER_AUDIT_EXCLUDE))
    db.refresh(user)
    return user


def update_user(db: Session, user: User, data: UserUpdate, actor: User) -> User:
    before = model_to_dict(user, USER_AUDIT_EXCLUDE)
    changes = data.model_dump(exclude_unset=True)
    if user.id == actor.id and (changes.get("is_active") is False or
                                ("role_id" in changes and changes["role_id"] != user.role_id)):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "You cannot deactivate yourself or change your own role")
    if "role_id" in changes and not db.get(Role, changes["role_id"]):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Role not found")
    if "email" in changes and db.query(User).filter(User.email == changes["email"], User.id != user.id).first():
        raise HTTPException(status.HTTP_409_CONFLICT, "Email already in use")
    for k, v in changes.items():
        setattr(user, k, v)
    audit_service.log_action(db, "user.update", actor, "user", user.id, before, model_to_dict(user, USER_AUDIT_EXCLUDE))
    db.refresh(user)
    return user


def admin_reset_password(db: Session, user: User, new_password: str, actor: User) -> None:
    user.password_hash = get_password_hash(new_password)
    user.password_changed_at = datetime.utcnow()
    user.failed_login_attempts = 0
    user.locked_until = None
    audit_service.log_action(db, "user.password_reset", actor, "user", user.id)


def unlock_user(db: Session, user: User, actor: User) -> None:
    user.failed_login_attempts = 0
    user.locked_until = None
    audit_service.log_action(db, "user.unlock", actor, "user", user.id)


def delete_user(db: Session, user: User, actor: User) -> None:
    """Soft-delete: users are referenced by audit logs, alerts and policies."""
    if user.id == actor.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "You cannot delete yourself")
    user.is_active = False
    audit_service.log_action(db, "user.deactivate", actor, "user", user.id)


# ---------- Roles ----------

def create_role(db: Session, data: RoleCreate, actor: User) -> Role:
    if db.query(Role).filter(Role.name == data.name).first():
        raise HTTPException(status.HTTP_409_CONFLICT, "Role already exists")
    role = Role(**data.model_dump(), is_system_role=False)
    db.add(role)
    db.flush()
    audit_service.log_action(db, "role.create", actor, "role", role.id, new_value=data.model_dump())
    db.refresh(role)
    return role


def update_role(db: Session, role: Role, data: RoleUpdate, actor: User) -> Role:
    if role.name == "super_admin":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "The super_admin role cannot be modified")
    before = {"description": role.description, "permissions": role.permissions}
    for k, v in data.model_dump(exclude_unset=True).items():
        setattr(role, k, v)
    audit_service.log_action(db, "role.update", actor, "role", role.id, before,
                             {"description": role.description, "permissions": role.permissions})
    db.refresh(role)
    return role


def delete_role(db: Session, role: Role, actor: User) -> None:
    if role.is_system_role:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "System roles cannot be deleted")
    if db.query(User).filter(User.role_id == role.id).count():
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Role is assigned to users")
    db.delete(role)
    audit_service.log_action(db, "role.delete", actor, "role", role.id, previous_value={"name": role.name})
