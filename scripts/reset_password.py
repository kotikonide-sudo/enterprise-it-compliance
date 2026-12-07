"""
Reset a console user's password from the server, for when nobody can sign in to do it in the UI.

    cd backend
    .venv\\Scripts\\python ..\\scripts\\reset_password.py                      # admin, random password
    .venv\\Scripts\\python ..\\scripts\\reset_password.py --user jdoe --password '...'
    .venv\\Scripts\\python ..\\scripts\\reset_password.py --user jdoe --disable-mfa

Also clears a lockout from failed sign-ins and re-activates the account. A generated password is
printed once. The reset is written to the audit log. Needs direct access to the database, so it
works against whatever DATABASE_URL backend/.env points at, production included.
"""
import argparse
from datetime import datetime

import _bootstrap  # noqa: F401
from database import SessionLocal
import models  # noqa: F401
from models.audit import AuditLog
from models.user import User
from security import get_password_hash
from seed_data import random_password
from utils.validators import validate_password_strength


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--user", default="admin", help="username to reset (default: admin)")
    ap.add_argument("--password", help="new password; omit to generate one")
    ap.add_argument("--disable-mfa", action="store_true", help="also turn off TOTP MFA for the account")
    args = ap.parse_args()

    if args.password:
        try:
            validate_password_strength(args.password)
        except ValueError as e:
            raise SystemExit(str(e))
    password = args.password or random_password()

    db = SessionLocal()
    try:
        user = db.query(User).filter_by(username=args.user).first()
        if not user:
            names = ", ".join(u for (u,) in db.query(User.username).order_by(User.username))
            raise SystemExit(f"No user '{args.user}'. Existing users: {names or '(none)'}")

        user.password_hash = get_password_hash(password)
        user.password_changed_at = datetime.utcnow()
        user.failed_login_attempts = 0
        user.locked_until = None
        user.is_active = True
        changes = {"password": "reset", "unlocked": True}
        if args.disable_mfa and user.mfa_enabled:
            user.mfa_enabled = False
            user.mfa_secret = None
            changes["mfa"] = "disabled"
        db.add(AuditLog(user_id=user.id, username=user.username, action="password_reset_cli",
                        resource_type="user", resource_id=str(user.id), new_value=changes,
                        details="Password reset with scripts/reset_password.py"))
        db.commit()

        print(f"Password reset for '{user.username}'.")
        if not args.password:
            print(f"\n  New password: {password}\n\n  (generated; shown only once - change it after sign-in)")
        if user.mfa_enabled:
            print("  MFA is still on for this account; use --disable-mfa if the authenticator is lost.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
