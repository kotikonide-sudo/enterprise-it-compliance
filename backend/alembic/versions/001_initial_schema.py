"""Initial schema

Creates every table from the ORM models (equivalent to scripts/setup_db.sql) and seeds
the default roles, compliance weights and system settings. On a database already built
with setup_db.sql, run `alembic stamp 001` instead of `upgrade`.

Revision ID: 001
Revises:
Create Date: 2026-11-04
"""
from alembic import op
import sqlalchemy as sa
from database import Base
import models  # noqa: F401

revision = "001"
down_revision = None
branch_labels = None
depends_on = None

ROLES = [
    ("super_admin", "Super Administrator", {"all": True}),
    ("it_admin", "IT Administrator", {k: True for k in (
        "endpoints", "policies", "compliance", "updates", "patches", "antivirus", "firewall", "usb", "software",
        "security", "groups", "alerts", "reports", "integrations")}),
    ("security_admin", "Security Administrator", {"endpoints": {"read": True}, **{k: True for k in (
        "policies", "compliance", "antivirus", "firewall", "usb", "alerts", "reports", "audit", "security")}}),
    ("auditor", "Auditor", {"endpoints": {"read": True}, "policies": {"read": True}, "compliance": {"read": True},
                            "reports": True, "audit": {"read": True}}),
    ("readonly", "Read-only User", {"endpoints": {"read": True}, "policies": {"read": True},
                                    "compliance": {"read": True}}),
]
WEIGHTS = [("usb", 15, 80), ("windows_update", 20, 80), ("security_patch", 20, 80), ("antivirus", 20, 90),
           ("firewall", 10, 90), ("bitlocker", 10, 90), ("account_security", 5, 80)]
SETTINGS = [
    ("agent_checkin_interval", 300, "agent", "Agent check-in interval in seconds"),
    ("offline_threshold_minutes", 30, "agent", "Minutes after which endpoint is marked offline"),
    ("compliance_threshold", 80, "compliance", "Minimum compliance score threshold"),
    ("alert_email_enabled", False, "notifications", "Enable email alerts"),
    ("session_timeout_minutes", 30, "security", "Session timeout in minutes"),
    ("max_failed_logins", 5, "security", "Maximum failed login attempts"),
    ("lockout_duration_minutes", 30, "security", "Account lockout duration in minutes"),
]


def upgrade() -> None:
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind)

    meta = sa.MetaData()
    meta.reflect(bind=bind, only=["roles", "compliance_weights", "system_settings"])
    op.bulk_insert(meta.tables["roles"], [
        {"name": n, "description": d, "permissions": p, "is_system_role": True} for n, d, p in ROLES])
    op.bulk_insert(meta.tables["compliance_weights"], [
        {"category": c, "weight": w, "threshold": t, "is_enabled": True} for c, w, t in WEIGHTS])
    op.bulk_insert(meta.tables["system_settings"], [
        {"setting_key": k, "setting_value": v, "category": c, "description": d} for k, v, c, d in SETTINGS])


def downgrade() -> None:
    Base.metadata.drop_all(bind=op.get_bind())
