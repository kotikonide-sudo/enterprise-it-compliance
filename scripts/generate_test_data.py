"""
Simulate a fleet of agents for demos and UI development. Run seed_data.py first.

    cd backend
    .venv\\Scripts\\python ..\\scripts\\generate_test_data.py --endpoints 60

Endpoints register and check in through the same service code the real agent API uses,
so compliance scores, alerts and policy results are produced by the actual backend logic.
Thirty days of compliance history is then back-filled so trend charts have data.
Do not run against a production database.
"""
import argparse
import random
from datetime import datetime, timedelta

import _bootstrap  # noqa: F401
from config import settings
from database import SessionLocal
import models  # noqa: F401
from models.compliance import ComplianceHistory
from models.endpoint import Endpoint
from models.group import EndpointGroup, EndpointGroupMember
from models.policy import Policy, PolicyAssignment
from models.settings import AgentVersion, Department
from models.software import SoftwareList
from models.usb import USBAllowlist
from models.user import User
from schemas.agent import AgentCheckinRequest, AgentRegisterRequest
from services import endpoint_service

MODELS = [("Dell", "Latitude 7440"), ("Dell", "OptiPlex 7010"), ("HP", "EliteBook 840 G10"), ("Lenovo", "ThinkPad T14 Gen 4"),
          ("Lenovo", "ThinkCentre M70q"), ("Microsoft", "Surface Laptop 5")]
OS = [("Windows 11 Enterprise", "23H2", "22631"), ("Windows 11 Enterprise", "22H2", "22621"), ("Windows 10 Enterprise", "22H2", "19045")]
FIRST = ["alex", "sam", "jordan", "taylor", "morgan", "casey", "riley", "jamie", "avery", "quinn", "drew", "parker"]
SOFTWARE = [("Google Chrome", "Google LLC", ["130.0.6723.92", "129.0.6668.101"]), ("Microsoft Edge", "Microsoft Corporation", ["130.0.2849.68"]),
            ("Microsoft 365 Apps for enterprise", "Microsoft Corporation", ["16.0.17928.20156"]), ("Zoom Workplace", "Zoom Video Communications", ["6.2.5"]),
            ("7-Zip 24.08 (x64)", "Igor Pavlov", ["24.08"]), ("Adobe Acrobat Reader", "Adobe", ["24.003.20180"]), ("Slack", "Slack Technologies", ["4.41.97"]),
            ("Notepad++ (64-bit x64)", "Notepad++ Team", ["8.7"]), ("Visual Studio Code", "Microsoft Corporation", ["1.95.1"]), ("Git", "The Git Development Community", ["2.47.0"])]
RISKY_SOFTWARE = [("uTorrent", "BitTorrent Inc.", ["3.6.0"]), ("TeamViewer", "TeamViewer", ["15.59.3"])]
UPDATES = [("KB5044284", "2026-10 Cumulative Update for Windows 11", "security", "critical"),
           ("KB5044033", "2026-10 .NET Framework Cumulative Update", "security", "important"),
           ("KB2267602", "Security Intelligence Update for Microsoft Defender", "definition", "unspecified"),
           ("KB5043178", "2026-09 Cumulative Update Preview", "critical", "moderate"),
           ("KB890830", "Windows Malicious Software Removal Tool", "critical", "important")]
PATCHES = [("KB5044284", "Windows 11 October 2026 security update", "critical", ["CVE-2026-38063", "CVE-2026-43573"]),
           ("KB5044033", ".NET Framework October 2026 security update", "high", ["CVE-2026-43483"]),
           ("KB5043937", "Windows kernel elevation of privilege fix", "high", ["CVE-2026-38193"]),
           ("KB5042881", "Remote Desktop Services RCE fix", "critical", ["CVE-2026-38077"]),
           ("KB5041585", "Windows Defender spoofing fix", "medium", []),
           ("KB5040442", "Print Spooler hardening", "low", [])]
USB_DEVICES = [("SanDisk Ultra USB 3.0", "SanDisk", "0781", "5581", "storage"), ("Kingston DataTraveler", "Kingston", "0951", "1666", "storage"),
               ("Logitech USB Receiver", "Logitech", "046D", "C52B", "hid"), ("Seagate Expansion HDD", "Seagate", "0BC2", "2322", "storage"),
               ("IronKey Encrypted", "Kingston", "0951", "1665", "storage")]


def iso(dt: datetime) -> str:
    return dt.replace(microsecond=0).isoformat()


def profile(rng: random.Random) -> str:
    """Most of the fleet is healthy; the rest has a realistic mix of problems."""
    return rng.choices(["healthy", "minor", "risky", "neglected"], weights=[55, 25, 13, 7])[0]


def telemetry(rng: random.Random, name: str, serial: str, prof: str, policies: list, now: datetime) -> dict:
    manufacturer, model = rng.choice(MODELS)
    os_name, edition, build = rng.choice(OS)
    healthy = prof == "healthy"
    bad = prof in ("risky", "neglected")
    user = rng.choice(FIRST) + "." + rng.choice(["smith", "lee", "patel", "garcia", "chen", "brown", "kim"])

    av_ok = healthy or rng.random() > (0.5 if bad else 0.15)
    av = {
        "product_name": "Windows Defender", "product_version": "4.18.24090.11", "engine_version": "1.1.24090.11",
        "is_installed": prof != "neglected" or rng.random() > 0.4,
        "real_time_protection": av_ok,
        "service_status": "running" if av_ok or rng.random() > 0.5 else "stopped",
        "definition_version": f"1.419.{rng.randint(100, 400)}.0",
        "definition_date": iso(now - timedelta(hours=rng.randint(1, 20) if not bad else rng.randint(1, 240))),
        "last_scan_date": iso(now - timedelta(days=rng.randint(0, 3) if not bad else rng.randint(0, 20))),
        "last_scan_type": rng.choice(["quick", "full"]),
        "threats_detected": 0 if not bad or rng.random() > 0.25 else rng.randint(1, 3),
    }
    fw_ok = healthy or rng.random() > (0.45 if bad else 0.1)
    fw = {"domain_profile_enabled": True, "private_profile_enabled": fw_ok or rng.random() > 0.5,
          "public_profile_enabled": fw_ok, "domain_inbound_action": "Block", "private_inbound_action": "Block",
          "public_inbound_action": "Block" if fw_ok else "Allow"}
    bl = "encrypted" if healthy or rng.random() > (0.5 if bad else 0.12) else rng.choice(["decrypted", "suspended", "encrypting"])
    admins = ["Administrator", "CORP\\Domain Admins"] + ([user] if bad and rng.random() > 0.4 else [])
    sec = {"bitlocker_status": bl, "bitlocker_percentage": 100 if bl == "encrypted" else rng.randint(10, 90) if bl == "encrypting" else 0,
           "encryption_method": "XtsAes256" if bl != "decrypted" else None, "tpm_present": True, "tpm_version": "2.0",
           "tpm_enabled": healthy or rng.random() > 0.1, "secure_boot_enabled": healthy or rng.random() > 0.15, "uefi_enabled": True,
           "local_admin_accounts": admins, "laps_configured": healthy or rng.random() > 0.3,
           "screen_lock_timeout": rng.choice([300, 600, 900]) if not bad else rng.choice([0, 1800, 600])}

    updates = []
    for kb, title, cls, sev in UPDATES:
        st = "installed" if healthy or rng.random() > (0.5 if bad else 0.2) else rng.choice(["pending", "pending", "failed", "awaiting_reboot"])
        updates.append({"update_id": f"{kb}-{cls}", "kb_article": kb, "title": title, "classification": cls, "severity": sev, "status": st,
                        "install_date": iso(now - timedelta(days=rng.randint(1, 20))) if st == "installed" else None,
                        "failure_reason": "0x80070643 - Fatal error during installation" if st == "failed" else None})
    patches = []
    for kb, title, sev, cves in PATCHES:
        st = "installed" if healthy or rng.random() > (0.55 if bad else 0.15) else rng.choice(["missing", "missing", "failed"])
        patches.append({"patch_id": kb, "kb_article": kb, "title": title, "severity": sev, "cve_ids": cves, "status": st,
                        "release_date": (now - timedelta(days=rng.randint(10, 60))).date().isoformat(),
                        "failure_reason": "Installer exited with 1603" if st == "failed" else None})

    software = [{"name": n, "publisher": p, "version": rng.choice(v), "install_date": (now - timedelta(days=rng.randint(5, 400))).date().isoformat(),
                 "size_bytes": rng.randint(20, 900) * 1024 * 1024} for n, p, v in rng.sample(SOFTWARE, rng.randint(5, len(SOFTWARE)))]
    if bad and rng.random() > 0.5:
        n, p, v = rng.choice(RISKY_SOFTWARE)
        software.append({"name": n, "publisher": p, "version": v[0]})

    usb_events = []
    for _ in range(rng.randint(0, 4 if bad else 2)):
        dname, mfr, vid, pid, dtype = rng.choice(USB_DEVICES)
        authorized = dname.startswith("IronKey") or dtype == "hid"
        action = "allowed" if authorized else ("blocked" if not bad or rng.random() > 0.3 else "connected")
        usb_events.append({"device_name": dname, "manufacturer": mfr, "vendor_id": vid, "product_id": pid, "device_type": dtype,
                           "serial_number": f"{rng.randint(10**9, 10**10 - 1)}", "action": action, "is_authorized": authorized,
                           "user_name": f"CORP\\{user}", "event_time": iso(now - timedelta(hours=rng.randint(1, 160)))})

    results = []
    for p in policies:
        compliant = healthy or rng.random() > (0.45 if bad else 0.1)
        results.append({"policy_id": p.policy_id, "is_compliant": compliant, "enforcement_status": "verified" if compliant else rng.choice(["failed", "applied"]),
                        "enforcement_message": None if compliant else f"{p.category} setting does not match policy"})

    return {
        "inventory": {"computer_name": name, "serial_number": serial, "manufacturer": manufacturer, "model": model, "operating_system": os_name,
                      "windows_edition": edition, "windows_build": build, "ip_address": f"10.{rng.randint(10, 40)}.{rng.randint(0, 254)}.{rng.randint(2, 254)}",
                      "mac_address": ":".join(f"{rng.randint(0, 255):02X}" for _ in range(6)), "domain_name": "corp.example.com",
                      "logged_in_user": f"CORP\\{user}", "agent_version": rng.choice(["1.0.0", "1.0.0", "1.0.0", "0.9.5"])},
        "antivirus": av, "firewall": fw, "security": sec, "updates": updates, "patches": patches,
        "software": software, "usb_events": usb_events, "policy_results": results,
    }


def ensure_reference_data(db, admin: User) -> list:
    """A few deployed policies, a blocklist entry and an allowlisted USB model, so every screen has content."""
    if not db.query(Policy).count():
        specs = [
            ("POL-USB-001", "Block removable storage", "usb", "enforce", {"storage_access": "block", "allow_hid": True, "allow_printers": True, "log_events": True, "allowlist_enforced": True}),
            ("POL-AV-001", "Defender real-time protection", "antivirus", "enforce", {"require_realtime": True, "max_definition_age_days": 3, "max_scan_age_days": 7, "required_product": "Windows Defender"}),
            ("POL-FW-001", "Firewall on for all profiles", "firewall", "enforce", {"domain_enabled": True, "private_enabled": True, "public_enabled": True, "public_inbound_action": "Block"}),
            ("POL-BL-001", "BitLocker on system drive", "bitlocker", "monitor", {"require_encryption": True, "encryption_method": "XtsAes256", "require_tpm": True}),
            ("POL-LOCK-001", "Screen lock within 15 minutes", "screen_lock", "monitor", {"max_timeout_seconds": 900, "require_password_on_wake": True}),
        ]
        for pid, name, cat, mode, cfg in specs:
            p = Policy(policy_id=pid, name=name, category=cat, enforcement_mode=mode, settings=cfg, deployment_status="deployed", created_by=admin.id)
            db.add(p)
            db.flush()
            db.add(PolicyAssignment(policy_id=p.id, target_type="all", assigned_by=admin.id))
        draft = Policy(policy_id="POL-UPD-001", name="Install security updates within 14 days", category="windows_update",
                       settings={"auto_install": True, "max_pending_days": 14, "allow_reboot": False}, created_by=admin.id)
        db.add(draft)
    if not db.query(SoftwareList).count():
        db.add(SoftwareList(name="uTorrent", publisher=None, list_type="block", reason="Peer-to-peer file sharing", added_by=admin.id))
        db.add(SoftwareList(name="TeamViewer", list_type="block", reason="Unapproved remote access tool", added_by=admin.id))
    if not db.query(USBAllowlist).count():
        db.add(USBAllowlist(vendor_id="0951", product_id="1665", description="IronKey encrypted drives (IT issued)", access_level="full", approved_by=admin.id))
    if not db.query(AgentVersion).count():
        db.add(AgentVersion(version="1.0.0", release_notes="Initial release", is_current=True))
    db.commit()
    return db.query(Policy).filter(Policy.deployment_status == "deployed").all()


def backfill_history(db, rng: random.Random, days: int = 30) -> None:
    """Synthetic daily history ending at each endpoint's current score, trending upward over the month."""
    now = datetime.utcnow()
    for ep in db.query(Endpoint).filter(Endpoint.status != "decommissioned"):
        current = float(ep.compliance_score or 0)
        start = max(0.0, current - rng.uniform(0, 20))
        for d in range(days, 0, -1):
            frac = (days - d) / days
            score = max(0.0, min(100.0, start + (current - start) * frac + rng.uniform(-4, 4)))
            db.add(ComplianceHistory(endpoint_id=ep.id, overall_score=round(score, 2), category_scores={},
                                     recorded_at=now - timedelta(days=d, hours=rng.randint(0, 6))))
    db.commit()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--endpoints", type=int, default=60)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()
    if settings.ENVIRONMENT == "production":
        raise SystemExit("Refusing to generate test data with ENVIRONMENT=production")

    rng = random.Random(args.seed)
    db = SessionLocal()
    try:
        admin = db.query(User).order_by(User.id).first()
        if not admin:
            raise SystemExit("Run seed_data.py first")
        policies = ensure_reference_data(db, admin)
        departments = db.query(Department).all()
        groups = {g.name: g for g in db.query(EndpointGroup).all()}
        now = datetime.utcnow()

        prefixes = {"IT": "IT", "Finance": "FIN", "HR": "HR", "Sales": "SAL", "Engineering": "ENG", "Operations": "OPS"}
        created = 0
        for i in range(args.endpoints):
            dep = rng.choice(departments)
            name = f"WS-{prefixes.get(dep.name, 'GEN')}-{i + 1:03d}"
            serial = f"SN{args.seed:02d}{i:05d}"
            if db.query(Endpoint).filter(Endpoint.serial_number == serial).first():
                continue
            reg = endpoint_service.register_agent(db, AgentRegisterRequest(computer_name=name, serial_number=serial, asset_tag=f"AT-{10000 + i}"))
            ep = db.get(Endpoint, reg["endpoint_id"])
            ep.department_id = dep.id
            ep.location = rng.choice(["HQ Floor 2", "HQ Floor 3", "Branch - Austin", "Branch - London", "Remote"])
            db.commit()
            payload = AgentCheckinRequest.model_validate(telemetry(rng, name, serial, profile(rng), policies, now))
            endpoint_service.ingest_checkin(db, ep, payload)
            # Spread last-seen times; ~10% have gone quiet
            ep.last_checkin = now - (timedelta(hours=rng.randint(2, 72)) if rng.random() < 0.1 else timedelta(minutes=rng.randint(0, 25)))
            if ep.last_checkin < now - timedelta(minutes=30):
                ep.status = "offline"
            target = groups.get("Pilot Ring") if i % 10 == 0 else groups.get("Executives") if i % 17 == 0 else groups.get("Production")
            if target:
                db.add(EndpointGroupMember(group_id=target.id, endpoint_id=ep.id, added_by=admin.id))
            db.commit()
            created += 1

        backfill_history(db, rng)
        print(f"Created {created} simulated endpoints with telemetry, alerts and 30 days of history.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
