"""End-to-end flow: agent registers, checks in, gets scored, policies flow down, alerts raise and clear."""
from datetime import datetime, timedelta
import pytest

NOW = datetime.utcnow()


def checkin_payload(**overrides):
    payload = {
        "inventory": {"computer_name": "WS-TEST-001", "serial_number": "SN-001", "manufacturer": "Dell",
                      "model": "Latitude 7440", "operating_system": "Windows 11 Enterprise", "windows_build": "22631",
                      "ip_address": "10.0.0.15", "mac_address": "00-1A-2B-3C-4D-5E", "logged_in_user": "CORP\\jdoe",
                      "agent_version": "1.0.0"},
        "antivirus": {"product_name": "Windows Defender", "is_installed": True, "real_time_protection": True,
                      "definition_date": (NOW - timedelta(hours=6)).isoformat(),
                      "last_scan_date": (NOW - timedelta(days=1)).isoformat(), "last_scan_type": "quick",
                      "service_status": "running", "threats_detected": 0},
        "firewall": {"domain_profile_enabled": True, "private_profile_enabled": True, "public_profile_enabled": True,
                     "public_inbound_action": "Block"},
        "security": {"bitlocker_status": "encrypted", "bitlocker_percentage": 100, "tpm_present": True,
                     "tpm_enabled": True, "secure_boot_enabled": True, "uefi_enabled": True,
                     "local_admin_accounts": ["Administrator"], "laps_configured": True, "screen_lock_timeout": 600},
        "updates": [{"update_id": "u-1", "title": "2026-10 Cumulative Update", "kb_article": "KB5099001",
                     "classification": "security", "severity": "critical", "status": "installed"}],
        "patches": [{"patch_id": "KB5099001", "title": "2026-10 Cumulative Update", "severity": "critical",
                     "status": "installed", "cve_ids": ["CVE-2026-1111"]}],
        "software": [{"name": "Google Chrome", "version": "130.0", "publisher": "Google LLC"}],
        "usb_events": [],
    }
    payload.update(overrides)
    return payload


@pytest.fixture(scope="module")
def agent(client):
    r = client.post("/api/agent/register", headers={"X-Agent-Secret": "test-agent-secret"},
                    json=checkin_payload()["inventory"])
    assert r.status_code == 200, r.text
    body = r.json()
    return {"endpoint_id": body["endpoint_id"], "headers": {"Authorization": f"Bearer {body['agent_token']}"}}


def test_health(client):
    assert client.get("/api/health").json() == {"status": "ok"}
    assert client.get("/api/health/ready").status_code == 200


def test_login_rejects_bad_password(client):
    r = client.post("/api/auth/login", json={"username": "admin", "password": "wrong"})
    assert r.status_code == 401


def test_register_rejects_bad_secret(client):
    r = client.post("/api/agent/register", headers={"X-Agent-Secret": "nope"}, json={"computer_name": "X"})
    assert r.status_code == 401


def test_agent_token_cannot_call_user_api(client, agent):
    assert client.get("/api/endpoints", headers=agent["headers"]).status_code == 401


def test_healthy_checkin_scores_100(client, admin, agent):
    r = client.post("/api/agent/checkin", headers=agent["headers"], json=checkin_payload())
    assert r.status_code == 200, r.text
    assert r.json()["compliance_score"] == 100.0

    ep = client.get(f"/api/endpoints/{agent['endpoint_id']}", headers=admin).json()
    assert ep["status"] == "online"
    assert ep["mac_address"] == "00:1A:2B:3C:4D:5E"

    alerts = client.get("/api/alerts", params={"endpoint_id": agent["endpoint_id"], "active_only": True},
                        headers=admin).json()
    assert alerts["total"] == 0


def test_unhealthy_checkin_raises_alerts_then_clears(client, admin, agent):
    bad = checkin_payload(
        antivirus={**checkin_payload()["antivirus"], "real_time_protection": False},
        firewall={**checkin_payload()["firewall"], "public_profile_enabled": False},
        usb_events=[{"device_name": "SanDisk Ultra", "device_type": "storage", "vendor_id": "0781",
                     "product_id": "5581", "serial_number": "ABC123", "action": "connected", "user_name": "jdoe"}],
    )
    r = client.post("/api/agent/checkin", headers=agent["headers"], json=bad)
    assert r.status_code == 200, r.text
    assert r.json()["compliance_score"] < 100

    types = {a["alert_type"] for a in client.get(
        "/api/alerts", params={"endpoint_id": agent["endpoint_id"], "active_only": True, "page_size": 100},
        headers=admin).json()["items"]}
    assert {"realtime_protection_off", "firewall_disabled", "usb_unauthorized"} <= types

    # Condition clears -> telemetry alerts auto-resolve (USB breach is an incident; stays open for review)
    client.post("/api/agent/checkin", headers=agent["headers"], json=checkin_payload())
    types = {a["alert_type"] for a in client.get(
        "/api/alerts", params={"endpoint_id": agent["endpoint_id"], "active_only": True, "page_size": 100},
        headers=admin).json()["items"]}
    assert "realtime_protection_off" not in types and "firewall_disabled" not in types


def test_policy_lifecycle_reaches_agent(client, admin, agent):
    r = client.post("/api/policies", headers=admin, json={"name": "Block USB storage", "category": "usb",
                                                         "enforcement_mode": "enforce"})
    assert r.status_code == 201, r.text
    pid = r.json()["id"]
    assert r.json()["settings"]["storage_access"] == "block"  # template defaults applied

    # Cannot deploy without a target
    assert client.post(f"/api/policies/{pid}/deploy", headers=admin,
                       json={"deployment_status": "deployed"}).status_code == 400

    assert client.post(f"/api/policies/{pid}/assignments", headers=admin,
                       json={"target_type": "all"}).status_code == 201
    assert client.post(f"/api/policies/{pid}/deploy", headers=admin,
                       json={"deployment_status": "deployed"}).status_code == 200

    resp = client.post("/api/agent/checkin", headers=agent["headers"], json=checkin_payload()).json()
    assert any(p["id"] == pid for p in resp["policies"])
    assert any(c["command_type"] == "refresh_policies" for c in resp["commands"])

    # Agent reports a violation -> alert + violation listing
    policy_key = resp["policies"][0]["policy_id"]
    client.post("/api/agent/checkin", headers=agent["headers"], json=checkin_payload(policy_results=[
        {"policy_id": policy_key, "is_compliant": False, "enforcement_status": "failed",
         "enforcement_message": "USBSTOR Start=3"}]))
    v = client.get("/api/policies/violations", headers=admin).json()
    assert v["total"] == 1

    # Approved exception removes the policy from the endpoint
    exc = client.post(f"/api/policies/{pid}/exceptions", headers=admin,
                      json={"endpoint_id": agent["endpoint_id"], "reason": "Lab device needs USB"}).json()
    client.post(f"/api/policies/exceptions/{exc['id']}/decision", headers=admin, json={"approve": True})
    resp = client.post("/api/agent/checkin", headers=agent["headers"], json=checkin_payload()).json()
    assert not any(p["id"] == pid for p in resp["policies"])


def test_command_round_trip(client, admin, agent):
    r = client.post("/api/antivirus/scan", headers=admin, json={"endpoint_ids": [agent["endpoint_id"]],
                                                                 "scan_type": "full"})
    assert r.status_code == 200
    resp = client.post("/api/agent/checkin", headers=agent["headers"], json=checkin_payload()).json()
    cmd = next(c for c in resp["commands"] if c["command_type"] == "av_scan")
    client.post("/api/agent/checkin", headers=agent["headers"],
                json=checkin_payload(command_results=[{"id": cmd["id"], "status": "completed", "message": "ok"}]))
    cmds = client.get(f"/api/endpoints/{agent['endpoint_id']}/commands", headers=admin).json()
    assert next(c for c in cmds if c["id"] == cmd["id"])["status"] == "completed"


def test_maintenance_windows_reach_agent(client, admin, agent):
    # The agent gates update installs on these; an empty list means "any time"
    r = client.post("/api/updates/maintenance-windows", headers=admin, json={
        "name": "Nightly", "day_of_week": 2, "start_time": "22:00", "end_time": "04:00", "allow_reboot": True})
    assert r.status_code == 201, r.text
    resp = client.post("/api/agent/checkin", headers=agent["headers"], json=checkin_payload()).json()
    assert {"day_of_week": 2, "start_time": "22:00", "end_time": "04:00", "allow_reboot": True} in resp["maintenance_windows"]
    client.delete(f"/api/updates/maintenance-windows/{r.json()['id']}", headers=admin)


def test_blocklisted_software_alerts(client, admin, agent):
    client.post("/api/software/lists", headers=admin, json={"name": "uTorrent", "list_type": "block",
                                                            "reason": "P2P"})
    client.post("/api/agent/checkin", headers=agent["headers"], json=checkin_payload(
        software=[{"name": "uTorrent 3.6", "version": "3.6", "publisher": "BitTorrent"}]))
    types = {a["alert_type"] for a in client.get("/api/alerts", headers=admin,
                                                 params={"active_only": True, "page_size": 100}).json()["items"]}
    assert "blocked_software" in types
    assert client.get("/api/software/overview", headers=admin).json()["blocked_installs"] == 1


@pytest.mark.parametrize("path", [
    "/api/compliance/dashboard", "/api/compliance/trend", "/api/compliance/departments",
    "/api/compliance/violations", "/api/compliance/recent-checkins", "/api/compliance/recent-alerts",
    "/api/compliance/weights", "/api/endpoints", "/api/endpoints/stats", "/api/policies", "/api/policies/templates",
    "/api/updates/overview", "/api/updates", "/api/updates/catalog", "/api/updates/maintenance-windows",
    "/api/patches/overview", "/api/patches", "/api/patches/vulnerable-endpoints", "/api/antivirus/overview",
    "/api/antivirus", "/api/firewall/overview", "/api/firewall", "/api/usb/overview", "/api/usb/events",
    "/api/usb/allowlist", "/api/software/overview", "/api/software/catalog", "/api/software/inventory",
    "/api/security/overview", "/api/security", "/api/groups", "/api/departments", "/api/alerts/overview",
    "/api/alerts", "/api/reports/types", "/api/reports/scheduled", "/api/audit", "/api/audit/actions",
    "/api/users", "/api/roles", "/api/integrations", "/api/settings", "/api/settings/effective",
    "/api/settings/system-info", "/api/settings/agent-versions", "/api/auth/me",
])
def test_read_endpoints(client, admin, agent, path):
    r = client.get(path, headers=admin)
    assert r.status_code == 200, f"{path}: {r.text}"


@pytest.mark.parametrize("path", ["summary", "compliance", "history", "policies", "updates", "patches", "software",
                                  "usb-events", "commands", "maintenance-windows"])
def test_endpoint_detail_tabs(client, admin, agent, path):
    r = client.get(f"/api/endpoints/{agent['endpoint_id']}/{path}", headers=admin)
    assert r.status_code == 200, f"{path}: {r.text}"


@pytest.mark.parametrize("report", ["compliance", "security", "patches", "usb", "software", "alerts", "endpoints"])
@pytest.mark.parametrize("fmt", ["csv", "excel", "pdf"])
def test_reports_render(client, admin, agent, report, fmt):
    r = client.get(f"/api/reports/generate/{report}", params={"format": fmt}, headers=admin)
    assert r.status_code == 200, r.text
    assert "attachment" in r.headers["content-disposition"]
    if fmt == "csv":
        assert r.content.split(b",")[0] in (b"\xef\xbb\xbfComputer", b"\xef\xbb\xbfCreated", b"\xef\xbb\xbfTime")
    elif fmt == "excel":
        assert r.content[:2] == b"PK"  # xlsx is a zip
    else:
        assert r.content[:5] == b"%PDF-"


def test_rbac_auditor_is_read_only(client, auditor):
    assert client.get("/api/endpoints", headers=auditor).status_code == 200
    assert client.post("/api/endpoints", headers=auditor, json={"computer_name": "X"}).status_code == 403
    assert client.get("/api/users", headers=auditor).status_code == 403


def test_audit_trail_records_changes(client, admin):
    actions = client.get("/api/audit/actions", headers=admin).json()
    for a in ("auth.login", "policy.create", "policy.deploy", "agent.register", "command.av_scan"):
        assert a in actions


def test_groups_and_bulk_import(client, admin, agent):
    g = client.post("/api/groups", headers=admin, json={"name": "Pilot", "group_type": "pilot",
                                                       "endpoint_ids": [agent["endpoint_id"]]})
    assert g.status_code == 201 and g.json()["member_count"] == 1
    client.post("/api/departments", headers=admin, json={"name": "Finance"})
    csv_body = "computer_name,asset_tag,department\nWS-FIN-001,AT-1,Finance\nWS-FIN-002,AT-2,Nowhere\n"
    r = client.post("/api/endpoints/import", headers=admin, files={"file": ("e.csv", csv_body, "text/csv")})
    assert r.status_code == 200
    assert r.json()["created"] == 1 and len(r.json()["errors"]) == 1


def test_decommission_revokes_agent(client, admin):
    reg = client.post("/api/agent/register", headers={"X-Agent-Secret": "test-agent-secret"},
                      json={"computer_name": "WS-OLD", "serial_number": "SN-OLD"}).json()
    hdr = {"Authorization": f"Bearer {reg['agent_token']}"}
    assert client.delete(f"/api/endpoints/{reg['endpoint_id']}", headers=admin).status_code == 200
    r = client.post("/api/agent/checkin", headers=hdr, json={"inventory": {"computer_name": "WS-OLD"}})
    assert r.status_code == 401


def test_integration_secrets_are_masked(client, admin):
    r = client.post("/api/integrations", headers=admin, json={
        "name": "SMTP", "integration_type": "email",
        "config": {"smtp_host": "smtp.example.com", "smtp_port": 587, "from_address": "a@example.com",
                   "smtp_password": "hunter2"}})
    assert r.status_code == 201
    assert r.json()["config"]["smtp_password"] == "********"


EXPORTS = {
    # path: (first header, whether rows name the computer)
    "/api/antivirus/export": ("Computer", True),
    "/api/firewall/export": ("Computer", True),
    "/api/security/export": ("Computer", True),
    "/api/updates/export": ("Computer", True),
    "/api/software/inventory/export": ("Computer", True),
    "/api/alerts/export": ("Created", False),
    "/api/patches/export": ("Patch", False),
}


def test_security_page_exports_in_every_format(client, admin, agent):
    client.post("/api/agent/checkin", headers=agent["headers"], json=checkin_payload())
    for path, (first, per_computer) in EXPORTS.items():
        r = client.get(path, headers=admin)
        assert r.status_code == 200, (path, r.text)
        lines = r.content.decode("utf-8-sig").splitlines()
        assert lines[0].split(",")[0] == first, path
        if per_computer:
            assert any(line.startswith("WS-TEST-001,") for line in lines[1:]), (path, lines[:3])
        for fmt in ("excel", "pdf"):
            r = client.get(path, headers=admin, params={"format": fmt})
            assert r.status_code == 200 and len(r.content) > 100, (path, fmt)
        assert client.get(path, headers=admin, params={"format": "xml"}).status_code == 422


def test_exports_follow_the_list_filters(client, admin, agent):
    client.post("/api/agent/checkin", headers=agent["headers"], json=checkin_payload())
    r = client.get("/api/firewall/export", headers=admin, params={"search": "no-such-computer"})
    assert r.content.decode("utf-8-sig").splitlines()[1:] == []


def test_list_cells_are_joined():
    from utils.export import _cell
    assert _cell(["Domain Admins", "localadmin"]) == "Domain Admins, localadmin"


def test_bitlocker_exempt_names_take_bitlocker_out_of_the_score(client, admin, agent):
    unencrypted = {**checkin_payload()["security"], "bitlocker_status": "decrypted", "bitlocker_percentage": 0}
    client.post("/api/agent/checkin", headers=agent["headers"], json=checkin_payload(security=unencrypted))
    ep = agent["endpoint_id"]

    def state():
        summary = client.get(f"/api/endpoints/{ep}/summary", headers=admin).json()
        row = client.get("/api/security", headers=admin, params={"search": "WS-TEST-001"}).json()["items"][0]
        not_encrypted = client.get("/api/security", headers=admin, params={"bitlocker_status": "decrypted,unknown"}).json()
        return (summary["category_scores"]["bitlocker"], row["bitlocker_exempt"],
                client.get("/api/compliance/dashboard", headers=admin).json()["security"]["bitlocker_issues"],
                not_encrypted["total"])

    assert state() == (0.0, False, 1, 1)
    try:
        r = client.put("/api/settings", headers=admin, json={"settings": {"bitlocker_exempt_names": ["ws-*"]}})
        assert r.status_code == 200, r.text
        assert state() == (None, True, 0, 0)
        assert client.get("/api/security/overview", headers=admin).json()["bitlocker_exempt"] == 1
        client.post("/api/agent/checkin", headers=agent["headers"], json=checkin_payload(security=unencrypted))
        alerts = client.get("/api/alerts", headers=admin, params={"alert_type": "bitlocker_not_encrypted",
                                                                  "endpoint_id": ep, "active_only": True}).json()
        assert alerts["total"] == 0
        # A laptop-style pattern doesn't match this name: BitLocker counts again
        client.put("/api/settings", headers=admin, json={"settings": {"bitlocker_exempt_names": ["LAP*"]}})
        assert state() == (0.0, False, 1, 1)
    finally:
        client.put("/api/settings", headers=admin, json={"settings": {"bitlocker_exempt_names": []}})
        client.post("/api/agent/checkin", headers=agent["headers"], json=checkin_payload())


def test_exempt_patterns_match_like_wildcards():
    from services.settings_service import is_bitlocker_exempt
    assert is_bitlocker_exempt("HYDWS112851", ["HYDWS*"])
    assert not is_bitlocker_exempt("HYDLAP1001", ["HYDWS*"])
    assert not is_bitlocker_exempt("HYDLP1022", ["*WS*"])
    assert not is_bitlocker_exempt(None, ["*"])
