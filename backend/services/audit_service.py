import json
import logging
from contextvars import ContextVar
from datetime import datetime
from typing import Any, Optional
from sqlalchemy.orm import Session
from models.audit import AuditLog
from models.user import User

logger = logging.getLogger(__name__)

# Populated per-request by AuditMiddleware so services don't need the Request object
request_context: ContextVar[dict] = ContextVar("request_context", default={})


def _jsonable(value: Any) -> Any:
    """Audit snapshots come from many callers; coerce datetimes/Decimals/etc. so the JSON column accepts them."""
    if value is None:
        return None
    return json.loads(json.dumps(value, default=str))


def log_action(
    db: Session,
    action: str,
    user: Optional[User] = None,
    resource_type: Optional[str] = None,
    resource_id: Any = None,
    previous_value: Any = None,
    new_value: Any = None,
    result: str = "success",
    details: Optional[str] = None,
    username: Optional[str] = None,
    commit: bool = True,
) -> AuditLog:
    ctx = request_context.get()
    entry = AuditLog(
        timestamp=datetime.utcnow(),
        user_id=user.id if user else None,
        username=user.username if user else username,
        action=action,
        resource_type=resource_type,
        resource_id=str(resource_id) if resource_id is not None else None,
        previous_value=_jsonable(previous_value),
        new_value=_jsonable(new_value),
        result=result,
        source_ip=ctx.get("ip"),
        user_agent=(ctx.get("user_agent") or "")[:500] or None,
        details=details,
    )
    db.add(entry)
    if commit:
        # Commits the caller's pending changes together with the audit row, so a
        # failure here must propagate: the business change didn't persist either.
        try:
            db.commit()
        except Exception:
            db.rollback()
            logger.exception("Commit failed while writing audit log for %s", action)
            raise
    return entry


def query_logs(db: Session, user_id: Optional[int] = None, action: Optional[str] = None,
               resource_type: Optional[str] = None, resource_id: Optional[str] = None,
               result: Optional[str] = None, search: Optional[str] = None,
               start: Optional[datetime] = None, end: Optional[datetime] = None):
    q = db.query(AuditLog)
    if user_id:
        q = q.filter(AuditLog.user_id == user_id)
    if action:
        q = q.filter(AuditLog.action.like(f"{action}%"))
    if resource_type:
        q = q.filter(AuditLog.resource_type == resource_type)
    if resource_id:
        q = q.filter(AuditLog.resource_id == resource_id)
    if result:
        q = q.filter(AuditLog.result == result)
    if start:
        q = q.filter(AuditLog.timestamp >= start)
    if end:
        q = q.filter(AuditLog.timestamp <= end)
    if search:
        like = f"%{search}%"
        q = q.filter((AuditLog.username.like(like)) | (AuditLog.action.like(like)) | (AuditLog.details.like(like)))
    return q.order_by(AuditLog.timestamp.desc())
