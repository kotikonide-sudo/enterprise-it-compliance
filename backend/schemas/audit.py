from datetime import datetime
from typing import Any, Optional
from schemas.common import ORMModel


class AuditLogOut(ORMModel):
    id: int
    timestamp: datetime
    user_id: Optional[int] = None
    username: Optional[str] = None
    action: str
    resource_type: Optional[str] = None
    resource_id: Optional[str] = None
    previous_value: Optional[Any] = None
    new_value: Optional[Any] = None
    result: str
    source_ip: Optional[str] = None
    user_agent: Optional[str] = None
    details: Optional[str] = None
