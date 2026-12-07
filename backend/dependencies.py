import json
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from database import get_db
from security import decode_token
from models.user import User

security_scheme = HTTPBearer()


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security_scheme),
    db: Session = Depends(get_db)
) -> User:
    token = credentials.credentials
    payload = decode_token(token)
    if payload is None or payload.get("type") != "access":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token"
        )

    user_id = payload.get("sub")
    if user_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token payload"
        )

    user = db.query(User).filter(User.id == int(user_id), User.is_active == True).first()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or inactive"
        )

    return user


def require_role(*allowed_roles: str):
    async def role_checker(current_user: User = Depends(get_current_user)):
        if current_user.role.name not in allowed_roles and current_user.role.name != "super_admin":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions"
            )
        return current_user
    return role_checker


def require_permission(resource: str, action: str = "read"):
    async def permission_checker(current_user: User = Depends(get_current_user)):
        permissions = current_user.role.permissions
        if isinstance(permissions, str):
            permissions = json.loads(permissions)

        if permissions.get("all"):
            return current_user

        resource_perm = permissions.get(resource)
        if resource_perm is True:
            return current_user
        if isinstance(resource_perm, dict) and resource_perm.get(action):
            return current_user

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Missing permission: {resource}.{action}"
        )
    return permission_checker


async def get_current_agent(
    credentials: HTTPAuthorizationCredentials = Depends(security_scheme),
    db: Session = Depends(get_db)
):
    """Authenticates an endpoint agent. Decommissioning clears agent_id, which revokes the token."""
    from models.endpoint import Endpoint

    payload = decode_token(credentials.credentials)
    if payload is None or payload.get("type") != "agent":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired agent token"
        )

    endpoint = db.query(Endpoint).filter(
        Endpoint.id == int(payload.get("sub", 0)),
        Endpoint.agent_id == payload.get("agent_id"),
        Endpoint.status != "decommissioned"
    ).first()
    if endpoint is None or endpoint.agent_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Agent registration revoked; re-register required"
        )

    return endpoint


class Pagination:
    def __init__(self, page: int = 1, page_size: int = 25, sort_by: str | None = None, sort_dir: str = "asc"):
        self.page = page
        self.page_size = page_size
        self.sort_by = sort_by
        self.sort_dir = sort_dir
