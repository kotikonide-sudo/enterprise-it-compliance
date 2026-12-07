import os

# Must be set before any app module reads config
os.environ["DATABASE_URL"] = "sqlite://"
os.environ["ENVIRONMENT"] = "test"
os.environ["AGENT_SECRET"] = "test-agent-secret"
os.environ["SECRET_KEY"] = "test-secret-key-0123456789abcdef0123456789"

import pytest
from fastapi.testclient import TestClient
from database import Base, SessionLocal, engine
import models  # noqa: F401
from models.compliance import ComplianceWeight
from models.user import Role, User
from security import get_password_hash

ADMIN_PASSWORD = "Adm1n!Passw0rd#"
ROLE_PERMS = {
    "super_admin": {"all": True},
    "auditor": {"endpoints": {"read": True}, "policies": {"read": True}, "compliance": {"read": True},
                "reports": True, "audit": {"read": True}},
}
WEIGHTS = [("usb", 15, 80), ("windows_update", 20, 80), ("security_patch", 20, 80), ("antivirus", 20, 90),
           ("firewall", 10, 90), ("bitlocker", 10, 90), ("account_security", 5, 80)]


@pytest.fixture(scope="session")
def client():
    Base.metadata.create_all(engine)
    db = SessionLocal()
    roles = {}
    for name, perms in ROLE_PERMS.items():
        roles[name] = Role(name=name, description=name, permissions=perms, is_system_role=True)
        db.add(roles[name])
    db.flush()
    db.add(User(username="admin", email="admin@example.com", full_name="Admin", role_id=roles["super_admin"].id,
                password_hash=get_password_hash(ADMIN_PASSWORD)))
    db.add(User(username="auditor", email="auditor@example.com", full_name="Auditor", role_id=roles["auditor"].id,
                password_hash=get_password_hash(ADMIN_PASSWORD)))
    for c, w, t in WEIGHTS:
        db.add(ComplianceWeight(category=c, weight=w, threshold=t))
    db.commit()
    db.close()

    from main import app
    with TestClient(app) as c:
        yield c
    Base.metadata.drop_all(engine)


def _login(client, username):
    r = client.post("/api/auth/login", json={"username": username, "password": ADMIN_PASSWORD})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture(scope="session")
def admin(client):
    return _login(client, "admin")


@pytest.fixture(scope="session")
def auditor(client):
    return _login(client, "auditor")
