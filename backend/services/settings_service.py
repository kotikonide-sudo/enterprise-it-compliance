"""Typed access to system_settings with sane fallbacks (used by many services)."""
from fnmatch import fnmatchcase
from typing import Any, List
from sqlalchemy import false, or_
from sqlalchemy.orm import Session
from models.settings import SystemSetting

DEFAULTS = {
    "agent_checkin_interval": 300,
    "offline_threshold_minutes": 30,
    "compliance_threshold": 80,
    "alert_email_enabled": False,
    "alert_email_recipients": [],
    "session_timeout_minutes": 30,
    "max_failed_logins": 5,
    "lockout_duration_minutes": 30,
    "av_definition_max_age_days": 3,
    "av_scan_max_age_days": 7,
    "max_local_admins": 2,
    "screen_lock_max_seconds": 900,
    "compliance_history_interval_minutes": 60,
    "escalation_rules": [],
    "organization_name": "Enterprise",
    "data_retention_days": 365,
    # Computer-name patterns (* and ? wildcards) that don't need BitLocker, e.g. ["*WS*"] for desktops
    "bitlocker_exempt_names": [],
}


def get_setting(db: Session, key: str, default: Any = None) -> Any:
    row = db.query(SystemSetting).filter(SystemSetting.setting_key == key).first()
    if row is None:
        return DEFAULTS.get(key, default)
    return row.setting_value


def get_int(db: Session, key: str) -> int:
    try:
        return int(get_setting(db, key))
    except (TypeError, ValueError):
        return int(DEFAULTS[key])


def set_setting(db: Session, key: str, value: Any, user_id: int | None = None, category: str | None = None) -> SystemSetting:
    row = db.query(SystemSetting).filter(SystemSetting.setting_key == key).first()
    if row is None:
        row = SystemSetting(setting_key=key, setting_value=value, category=category, updated_by=user_id)
        db.add(row)
    else:
        row.setting_value = value
        row.updated_by = user_id
    return row


def bitlocker_exempt_patterns(db: Session) -> List[str]:
    value = get_setting(db, "bitlocker_exempt_names") or []
    if isinstance(value, str):
        value = value.split(",")
    return [str(v).strip().upper() for v in value if str(v).strip()]


def is_bitlocker_exempt(computer_name: str | None, patterns: List[str]) -> bool:
    name = (computer_name or "").upper()
    return bool(name) and any(fnmatchcase(name, p) for p in patterns)


def bitlocker_exempt_clause(column, patterns: List[str]):
    """SQL condition matching the exempt computer names (case-insensitive); never true when there are none."""
    if not patterns:
        return false()
    likes = []
    for p in patterns:
        like = p.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_").replace("*", "%").replace("?", "_")
        likes.append(column.ilike(like, escape="\\"))
    return or_(*likes)
