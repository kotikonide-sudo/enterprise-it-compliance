"""
Remove what generate_test_data.py created, leaving real agent data in place.

    cd backend
    .venv\\Scripts\\python ..\\scripts\\purge_test_data.py            # dry run: counts only
    .venv\\Scripts\\python ..\\scripts\\purge_test_data.py --apply

Simulated endpoints are identified by their serial (SN<seed><5 digits>); demo policies, blocklist
entries and the USB allowlist entry by the exact values the generator writes. Child rows are deleted
explicitly because SQLite does not enforce ON DELETE CASCADE by default.
Remaining endpoints are re-scored afterwards so results from deleted policies stop counting.
"""
import argparse
import re

import _bootstrap  # noqa: F401
from config import settings
from database import SessionLocal
import models  # noqa: F401
from models.alert import Alert, AlertNote
from models.compliance import ComplianceHistory
from models.endpoint import AgentCommand, Endpoint
from models.firewall import FirewallStatus
from models.antivirus import AntivirusStatus
from models.group import EndpointGroupMember
from models.patch import EndpointPatch, PatchInventory
from models.policy import Policy, PolicyAssignment, PolicyException, PolicyResult
from models.security import DeviceSecurity
from models.software import SoftwareInventory, SoftwareList
from models.update import UpdateInventory
from models.usb import USBAllowlist, USBEvent
from services import compliance_service

DEMO_POLICIES = ["POL-USB-001", "POL-AV-001", "POL-FW-001", "POL-BL-001", "POL-LOCK-001", "POL-UPD-001"]
DEMO_SOFTWARE = [("uTorrent", "Peer-to-peer file sharing"), ("TeamViewer", "Unapproved remote access tool")]
DEMO_USB = ("0951", "1665", "IronKey encrypted drives (IT issued)")
ENDPOINT_CHILDREN = [AntivirusStatus, FirewallStatus, DeviceSecurity, UpdateInventory, EndpointPatch, SoftwareInventory,
                     USBEvent, PolicyResult, PolicyException, ComplianceHistory, AgentCommand, EndpointGroupMember]


def delete_alerts(db, *criteria) -> int:
    ids = [a.id for a in db.query(Alert.id).filter(*criteria)]
    if ids:
        db.query(AlertNote).filter(AlertNote.alert_id.in_(ids)).delete(synchronize_session=False)
        db.query(Alert).filter(Alert.id.in_(ids)).delete(synchronize_session=False)
    return len(ids)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=42, help="seed generate_test_data.py was run with")
    ap.add_argument("--keep-policies", action="store_true", help="only remove simulated endpoints")
    ap.add_argument("--apply", action="store_true", help="actually delete (default is a dry run)")
    args = ap.parse_args()
    if settings.ENVIRONMENT == "production":
        raise SystemExit("Refusing to purge with ENVIRONMENT=production")

    pattern = re.compile(rf"^SN{args.seed:02d}\d{{5}}$")
    db = SessionLocal()
    try:
        candidates = db.query(Endpoint).filter(Endpoint.serial_number.like(f"SN{args.seed:02d}%")).all()
        ep_ids = [e.id for e in candidates if pattern.match(e.serial_number or "")]
        policies = [] if args.keep_policies else db.query(Policy).filter(Policy.policy_id.in_(DEMO_POLICIES)).all()
        pol_ids = [p.id for p in policies]
        counts = {"endpoints": len(ep_ids), "policies": len(pol_ids)}

        if ep_ids:
            counts["alerts"] = delete_alerts(db, Alert.endpoint_id.in_(ep_ids))
            for model in ENDPOINT_CHILDREN:
                db.query(model).filter(model.endpoint_id.in_(ep_ids)).delete(synchronize_session=False)
            db.query(Endpoint).filter(Endpoint.id.in_(ep_ids)).delete(synchronize_session=False)
        if pol_ids:
            counts["alerts"] = counts.get("alerts", 0) + delete_alerts(db, Alert.policy_id.in_(pol_ids))
            for model in (PolicyResult, PolicyException, PolicyAssignment):
                db.query(model).filter(model.policy_id.in_(pol_ids)).delete(synchronize_session=False)
            db.query(Policy).filter(Policy.id.in_(pol_ids)).delete(synchronize_session=False)
        if not args.keep_policies:
            counts["software_list"] = sum(
                db.query(SoftwareList).filter(SoftwareList.name == n, SoftwareList.reason == r).delete(synchronize_session=False)
                for n, r in DEMO_SOFTWARE)
            vid, pid, desc = DEMO_USB
            counts["usb_allowlist"] = db.query(USBAllowlist).filter(
                USBAllowlist.vendor_id == vid, USBAllowlist.product_id == pid, USBAllowlist.description == desc).delete(synchronize_session=False)
        # Patch catalogue rows nothing references any more (the simulated KBs)
        referenced = db.query(EndpointPatch.patch_id).distinct()
        counts["patch_catalogue"] = db.query(PatchInventory).filter(~PatchInventory.id.in_(referenced)).delete(synchronize_session=False)

        if not args.apply:
            db.rollback()
            print("Dry run, nothing deleted:", counts)
            return
        db.commit()
        rescored = compliance_service.recalculate_all(db)
        print("Deleted:", counts, f"| re-scored {rescored} remaining endpoint(s)")
    finally:
        db.close()


if __name__ == "__main__":
    main()
