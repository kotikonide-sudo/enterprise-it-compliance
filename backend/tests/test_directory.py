"""Active Directory computer sync, against ldap3's in-memory mock directory."""
import uuid
from datetime import datetime, timedelta
import pytest
from ldap3 import MOCK_SYNC, OFFLINE_AD_2012_R2, Connection, Server
from services import directory_service

BASE = "DC=corp,DC=test"
BIND_DN = f"CN=svc-compliance,OU=Service,{BASE}"


def filetime(dt: datetime) -> int:
    return int((dt - datetime(1601, 1, 1)).total_seconds() * 10_000_000)


def computer(conn, name, ou="OU=Laptops,OU=HYD", enabled=True, logon_days_ago=1, os="Windows 11 Enterprise"):
    attrs = {"objectClass": ["top", "person", "organizationalPerson", "user", "computer"], "objectCategory": "computer",
             "cn": name, "sAMAccountName": f"{name}$", "dNSHostName": f"{name.lower()}.corp.test",
             "objectGUID": uuid.uuid4().bytes_le, "operatingSystem": os, "operatingSystemVersion": "10.0 (22631)",
             "userAccountControl": 4096 if enabled else 4098, "whenCreated": "20240115093000.0Z"}
    if logon_days_ago is not None:
        attrs["lastLogonTimestamp"] = filetime(datetime.utcnow() - timedelta(days=logon_days_ago))
    dn = f"CN={name},{ou},{BASE}"
    conn.strategy.add_entry(dn, attrs)
    return dn


@pytest.fixture(scope="module")
def directory():
    conn = Connection(Server("dc01.corp.test", get_info=OFFLINE_AD_2012_R2), user=BIND_DN, password="pw",
                      client_strategy=MOCK_SYNC)
    conn.strategy.add_entry(BASE, {"objectClass": ["top", "domain"], "dc": "corp"})
    conn.strategy.add_entry(BIND_DN, {"objectClass": ["top", "person", "user"], "userPassword": "pw"})
    dns = {
        "managed": computer(conn, "DIR-PC-1"),
        "missing": computer(conn, "DIR-PC-2"),
        "stale": computer(conn, "DIR-PC-3", logon_days_ago=200),
        "never": computer(conn, "DIR-PC-5", ou="CN=Computers", logon_days_ago=None),
        "disabled": computer(conn, "DIR-PC-4", enabled=False),
        "server": computer(conn, "DIR-SRV-1", ou="OU=Servers", os="Windows Server 2012 R2 Standard"),
    }
    return conn, dns


@pytest.fixture
def ad(client, admin, directory, monkeypatch):
    conn, dns = directory
    monkeypatch.setattr(directory_service, "_connect", lambda cfg: directory_service._bind(conn))
    r = client.post("/api/integrations", headers=admin, json={
        "name": f"AD {uuid.uuid4().hex[:6]}", "integration_type": "active_directory", "is_enabled": True,
        "config": {"host": "dc01.corp.test", "use_ssl": True, "base_dn": BASE, "bind_user": BIND_DN,
                   "bind_password": "pw"}})
    assert r.status_code == 201, r.text
    yield r.json()["id"], conn, dns
    client.delete(f"/api/integrations/{r.json()['id']}", headers=admin)


def register(client, name):
    r = client.post("/api/agent/register", headers={"X-Agent-Secret": "test-agent-secret"},
                    json={"computer_name": name, "serial_number": f"SN-{name}"})
    assert r.status_code == 200, r.text
    return r.json()["endpoint_id"]


def test_sync_mirrors_computers_and_links_agents(client, admin, ad):
    integration_id, conn, dns = ad
    endpoint_id = register(client, "DIR-PC-1")

    r = client.post(f"/api/integrations/{integration_id}/sync", headers=admin)
    assert r.status_code == 200, r.text
    assert r.json()["success"], r.json()
    assert r.json()["total"] == 6 and r.json()["added"] == 6 and r.json()["linked"] == 1

    s = client.get("/api/directory/summary", headers=admin).json()
    assert (s["managed"], s["missing_agent"], s["stale"], s["disabled"]) == (1, 2, 2, 1)
    assert s["coverage_percent"] == 33.3
    assert s["sources"][0]["status"] == "connected" and s["sources"][0]["last_sync"]

    rows = {c["name"]: c for c in client.get("/api/directory/computers", headers=admin,
                                             params={"page_size": 100}).json()["items"]}
    pc1 = rows["DIR-PC-1"]
    assert pc1["coverage"] == "managed" and pc1["endpoint_id"] == endpoint_id
    assert pc1["ou"] == "HYD/Laptops" and pc1["dns_hostname"] == "dir-pc-1.corp.test"
    assert pc1["when_created"].startswith("2024-01-15")
    assert rows["DIR-PC-5"]["ou"] == "Computers" and rows["DIR-PC-5"]["last_logon"] is None
    assert rows["DIR-PC-4"]["enabled"] is False

    missing = client.get("/api/directory/computers", headers=admin, params={"coverage": "missing_agent"}).json()
    assert {c["name"] for c in missing["items"]} == {"DIR-PC-2", "DIR-SRV-1"}
    servers = client.get("/api/directory/computers", headers=admin, params={"os": "Server"}).json()
    assert [c["name"] for c in servers["items"]] == ["DIR-SRV-1"]

    orphans = {e["computer_name"] for e in client.get("/api/directory/agents-not-in-directory", headers=admin).json()}
    assert "DIR-PC-1" not in orphans


def test_resync_updates_and_removes(client, admin, ad):
    integration_id, conn, dns = ad
    client.post(f"/api/integrations/{integration_id}/sync", headers=admin)
    conn.strategy.remove_entry(dns["server"])
    endpoint_id = register(client, "DIR-PC-2")  # agent installed since the last sync
    try:
        r = client.post(f"/api/integrations/{integration_id}/sync", headers=admin).json()
        assert (r["total"], r["added"], r["removed"]) == (5, 0, 1)
        rows = {c["name"]: c for c in client.get("/api/directory/computers", headers=admin).json()["items"]}
        assert "DIR-SRV-1" not in rows and rows["DIR-PC-2"]["endpoint_id"] == endpoint_id
    finally:
        computer(conn, "DIR-SRV-1", ou="OU=Servers", os="Windows Server 2012 R2 Standard")


def test_failed_sync_keeps_data_and_backs_off(client, admin, ad, monkeypatch):
    integration_id, conn, dns = ad
    client.post(f"/api/integrations/{integration_id}/sync", headers=admin)

    def bad_password(cfg):
        raise PermissionError("Bind failed: 80090308: LdapErr: DSID-0C09044E, data 52e")
    monkeypatch.setattr(directory_service, "_connect", bad_password)
    r = client.post(f"/api/integrations/{integration_id}/sync", headers=admin).json()
    assert not r["success"] and "52e" in r["message"]
    s = client.get("/api/directory/summary", headers=admin).json()
    assert s["total"] == 6 and s["sources"][0]["status"] == "error"

    # The scheduler must not retry a failing bind straight away (account lockout)
    from database import SessionLocal
    db = SessionLocal()
    try:
        assert directory_service.sync_due(db) == 0
    finally:
        db.close()


def test_test_button_binds_and_deleting_removes_computers(client, admin, ad):
    integration_id, conn, dns = ad
    r = client.post(f"/api/integrations/{integration_id}/test", headers=admin).json()
    assert r["success"] and "read DC=corp,DC=test" in r["message"]
    client.post(f"/api/integrations/{integration_id}/sync", headers=admin)
    client.delete(f"/api/integrations/{integration_id}", headers=admin)
    assert client.get("/api/directory/summary", headers=admin).json()["total"] == 0


def test_sync_requires_integration_write(client, auditor, ad):
    integration_id, conn, dns = ad
    assert client.post(f"/api/integrations/{integration_id}/sync", headers=auditor).status_code == 403
    assert client.get("/api/directory/summary", headers=auditor).status_code == 200


def test_refuses_plaintext_bind_by_default():
    cfg = {"host": "dc01.corp.test", "base_dn": BASE, "bind_user": "svc", "bind_password": "pw"}
    with pytest.raises(ValueError, match="unencrypted"):
        directory_service._connect(cfg)


def test_filter_and_value_parsing():
    assert directory_service._search_filter({}) == "(objectCategory=computer)"
    assert directory_service._search_filter({"computer_filter": "(operatingSystem=Windows*)"}) == \
        "(&(objectCategory=computer)(operatingSystem=Windows*))"
    assert directory_service._ou_path(r"CN=PC\,1,OU=Laptops,OU=HYD,DC=corp,DC=test") == "HYD/Laptops"
    when = datetime(2026, 10, 1, 8, 30)
    entry = {"raw_attributes": {"lastLogonTimestamp": [str(filetime(when)).encode()]}}
    assert abs(directory_service._filetime(entry, "lastLogonTimestamp") - when) < timedelta(seconds=1)
    assert directory_service._filetime({"raw_attributes": {"x": [b"9223372036854775807"]}}, "x") is None


def windows_output(name, guid, logon_days_ago=1):
    """One line of ad_search.ps1 output."""
    import base64
    return {"distinguishedName": f"CN={name},OU=Laptops,{BASE}", "sAMAccountName": f"{name}$", "cn": name,
            "objectGUID": "base64:" + base64.b64encode(guid.bytes_le).decode(), "operatingSystem": "Windows 11 Pro",
            "userAccountControl": "4096", "lastLogonTimestamp": str(filetime(datetime.utcnow() - timedelta(days=logon_days_ago))),
            "whenCreated": "20200824110650.0Z"}


def test_windows_sign_in_needs_no_stored_credentials(client, admin, monkeypatch):
    guid = uuid.uuid4()
    calls = []

    def fake_run(cfg, mode, base):
        calls.append((mode, cfg.get("host"), directory_service._search_filter(cfg)))
        if mode == "check":
            return [{"server": "dc01.corp.test", "identity": "CORP\\svc", "dn": BASE}]
        return [windows_output("WIN-PC-1", guid)]
    monkeypatch.setattr(directory_service, "_run_windows", fake_run)

    r = client.post("/api/integrations", headers=admin, json={
        "name": "AD windows", "integration_type": "active_directory", "is_enabled": True,
        "config": {"windows_auth": True, "base_dn": BASE}})
    assert r.status_code == 201, r.text
    integration_id = r.json()["id"]
    try:
        t = client.post(f"/api/integrations/{integration_id}/test", headers=admin).json()
        assert t["success"] and "Windows sign-in" in t["message"] and "CORP\\svc" in t["message"]
        s = client.post(f"/api/integrations/{integration_id}/sync", headers=admin).json()
        assert s["success"] and s["total"] == 1, s
        row = next(c for c in client.get("/api/directory/computers", headers=admin, params={"search": "WIN-PC-1"})
                   .json()["items"])
        assert row["ou"] == "Laptops" and row["coverage"] == "missing_agent"
        assert row["when_created"].startswith("2020-08-24")
        assert calls[-1] == ("search", None, "(objectCategory=computer)")
    finally:
        client.delete(f"/api/integrations/{integration_id}", headers=admin)


def test_password_mode_still_requires_credentials(client, admin):
    r = client.post("/api/integrations", headers=admin, json={
        "name": "AD missing creds", "integration_type": "active_directory", "is_enabled": True,
        "config": {"host": "dc01.corp.test", "base_dn": BASE}})
    assert r.status_code == 422 and "bind_user" in r.json()["detail"]


def test_windows_entry_decodes_binary_values():
    guid = uuid.uuid4()
    entry = directory_service._windows_entry(windows_output("WIN-PC-2", guid))
    values = directory_service.parse_entry(entry)
    assert values["object_guid"] == str(guid) and values["name"] == "WIN-PC-2" and values["enabled"]


def test_export_follows_the_list_filters(client, admin, ad):
    integration_id, conn, dns = ad
    client.post(f"/api/integrations/{integration_id}/sync", headers=admin)
    r = client.get("/api/directory/computers/export", headers=admin, params={"coverage": "missing_agent"})
    assert r.status_code == 200 and "ad_computers_missing_agent" in r.headers["content-disposition"]
    lines = r.content.decode("utf-8-sig").splitlines()
    assert lines[0].startswith("Name,DNS name,OU")
    listed = client.get("/api/directory/computers", headers=admin, params={"coverage": "missing_agent"}).json()
    assert sorted(line.split(",")[0] for line in lines[1:]) == sorted(c["name"] for c in listed["items"])
    assert len(lines) > 1
    assert all(",No agent," in line for line in lines[1:])
    for fmt in ("excel", "pdf"):
        for params in ({}, {"coverage": "missing_agent"}):  # the filtered title has a ':' (invalid in sheet names)
            r = client.get("/api/directory/computers/export", headers=admin, params={**params, "format": fmt})
            assert r.status_code == 200, (fmt, params)


def test_several_base_dns_are_each_searched_and_overlaps_kept_once(monkeypatch):
    shared, only_b = uuid.uuid4(), uuid.uuid4()
    searched = []

    def fake_run(cfg, mode, base):
        searched.append((mode, base))
        if mode == "check":
            return [{"server": "dc01.corp.test", "identity": "CORP\\svc", "dn": base}]
        if base.startswith("OU=A"):
            return [windows_output("PC-SHARED", shared)]
        return [windows_output("PC-SHARED", shared), windows_output("PC-B", only_b)]
    monkeypatch.setattr(directory_service, "_run_windows", fake_run)

    cfg = {"windows_auth": True, "base_dn": f" OU=A,{BASE} ;\nOU=USB SU,{BASE};; "}
    assert directory_service._base_dns(cfg) == [f"OU=A,{BASE}", f"OU=USB SU,{BASE}"]
    names = sorted(e["raw_attributes"]["cn"][0].decode() for e in directory_service._fetch(cfg))
    assert names == ["PC-B", "PC-SHARED"]
    assert [b for m, b in searched] == [f"OU=A,{BASE}", f"OU=USB SU,{BASE}"]
    assert f"OU=USB SU,{BASE}" in directory_service.check(cfg)
    with pytest.raises(ValueError):
        directory_service._base_dns({"base_dn": " ; "})
