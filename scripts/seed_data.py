"""
Create the schema (if missing) and seed reference data plus an initial admin account.

    cd backend
    .venv\\Scripts\\python ..\\scripts\\seed_data.py [--admin-user admin] [--admin-password ...]

Safe to re-run: existing rows are left alone. If --admin-password is omitted a random one is
generated and printed once.
"""
import argparse
import secrets
import string

import _bootstrap  # noqa: F401
from database import Base, SessionLocal, engine
import models  # noqa: F401
from models.compliance import ComplianceWeight
from models.group import EndpointGroup
from models.settings import Department, SystemSetting
from models.user import Role, User
from security import get_password_hash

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
DEPARTMENTS = [("IT", "Information Technology"), ("Finance", "Finance & Accounting"), ("HR", "Human Resources"),
               ("Sales", "Sales"), ("Engineering", "Product Engineering"), ("Operations", "Operations")]
GROUPS = [("Pilot Ring", "pilot", "Early adopters who receive policies first"),
          ("Production", "production", "General fleet"),
          ("Executives", "custom", "Leadership devices")]


def random_password(n: int = 16) -> str:
    # Guarantee each character class so it passes validate_password_strength
    pools = [string.ascii_uppercase, string.ascii_lowercase, string.digits, "!@#$%^&*-_"]
    chars = [secrets.choice(p) for p in pools] + [secrets.choice("".join(pools)) for _ in range(n - 4)]
    secrets.SystemRandom().shuffle(chars)
    return "".join(chars)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--admin-user", default="admin")
    ap.add_argument("--admin-email", default="admin@example.com")
    ap.add_argument("--admin-password")
    args = ap.parse_args()

    Base.metadata.create_all(engine)
    db = SessionLocal()
    try:
        for name, desc, perms in ROLES:
            if not db.query(Role).filter_by(name=name).first():
                db.add(Role(name=name, description=desc, permissions=perms, is_system_role=True))
        for cat, w, t in WEIGHTS:
            if not db.query(ComplianceWeight).filter_by(category=cat).first():
                db.add(ComplianceWeight(category=cat, weight=w, threshold=t))
        for key, val, cat, desc in SETTINGS:
            if not db.query(SystemSetting).filter_by(setting_key=key).first():
                db.add(SystemSetting(setting_key=key, setting_value=val, category=cat, description=desc))
        for name, desc in DEPARTMENTS:
            if not db.query(Department).filter_by(name=name).first():
                db.add(Department(name=name, description=desc))
        db.flush()

        super_admin = db.query(Role).filter_by(name="super_admin").one()
        admin = db.query(User).filter_by(username=args.admin_user).first()
        password = None
        if not admin:
            password = args.admin_password or random_password()
            admin = User(username=args.admin_user, email=args.admin_email, full_name="System Administrator",
                         role_id=super_admin.id, password_hash=get_password_hash(password))
            db.add(admin)
            db.flush()
        for name, gtype, desc in GROUPS:
            if not db.query(EndpointGroup).filter_by(name=name).first():
                db.add(EndpointGroup(name=name, group_type=gtype, description=desc, created_by=admin.id))
        db.commit()

        print("Seed complete.")
        if password:
            print(f"\n  Admin username: {args.admin_user}\n  Admin password: {password}\n")
            if not args.admin_password:
                print("  (generated; shown only once - change it after first sign-in)")
        else:
            print(f"Admin user '{args.admin_user}' already exists; password unchanged.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
