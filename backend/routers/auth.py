from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session
from database import get_db
from dependencies import get_current_user
from middleware.rate_limiter import LOGIN_LIMIT, limiter
from models.user import User
from schemas.common import MessageResponse
from schemas.user import (LoginRequest, MFASetupResponse, MFAVerifyRequest, PasswordChange, RefreshRequest,
                          TokenResponse, UserOut)
from services import audit_service, auth_service

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login", response_model=TokenResponse)
@limiter.limit(LOGIN_LIMIT)
def login(request: Request, body: LoginRequest, db: Session = Depends(get_db)):
    return auth_service.authenticate(db, body.username, body.password, body.mfa_code)


@router.post("/refresh", response_model=TokenResponse)
@limiter.limit(LOGIN_LIMIT)
def refresh(request: Request, body: RefreshRequest, db: Session = Depends(get_db)):
    return auth_service.refresh(db, body.refresh_token)


@router.post("/logout", response_model=MessageResponse)
def logout(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    # JWTs are stateless; the client discards them. Recorded for the audit trail.
    audit_service.log_action(db, "auth.logout", user, "user", user.id)
    return {"message": "Logged out"}


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user


@router.post("/change-password", response_model=MessageResponse)
def change_password(body: PasswordChange, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    auth_service.change_password(db, user, body.current_password, body.new_password)
    return {"message": "Password changed"}


@router.post("/mfa/setup", response_model=MFASetupResponse)
def mfa_setup(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return auth_service.mfa_setup(db, user)


@router.post("/mfa/enable", response_model=MessageResponse)
def mfa_enable(body: MFAVerifyRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    auth_service.mfa_enable(db, user, body.code)
    return {"message": "MFA enabled"}


@router.post("/mfa/disable", response_model=MessageResponse)
def mfa_disable(body: MFAVerifyRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    auth_service.mfa_disable(db, user, body.code)
    return {"message": "MFA disabled"}
