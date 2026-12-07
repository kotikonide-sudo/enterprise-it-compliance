"""Background maintenance jobs. Started from main.py lifespan (disabled in tests)."""
import logging
from datetime import datetime, timedelta
from apscheduler.schedulers.background import BackgroundScheduler
from database import SessionLocal
from models.audit import AuditLog
from models.compliance import ComplianceHistory
from models.usb import USBAllowlist
from services import (alert_service, directory_service, endpoint_service, policy_service, report_service,
                      settings_service)

logger = logging.getLogger(__name__)
scheduler = BackgroundScheduler(timezone="UTC")


def _job(fn):
    def wrapper():
        db = SessionLocal()
        try:
            result = fn(db)
            logger.debug("%s -> %s", fn.__name__, result)
        except Exception:
            db.rollback()
            logger.exception("Scheduled job %s failed", fn.__name__)
        finally:
            db.close()
    wrapper.__name__ = fn.__name__
    return wrapper


def expire_usb_allowlist(db) -> int:
    n = (db.query(USBAllowlist)
         .filter(USBAllowlist.is_active == True, USBAllowlist.expires_at.isnot(None),
                 USBAllowlist.expires_at <= datetime.utcnow())
         .update({USBAllowlist.is_active: False}, synchronize_session=False))
    db.commit()
    return n


def purge_old_data(db) -> int:
    days = settings_service.get_int(db, "data_retention_days")
    cutoff = datetime.utcnow() - timedelta(days=days)
    n = db.query(ComplianceHistory).filter(ComplianceHistory.recorded_at < cutoff).delete(synchronize_session=False)
    # Audit logs are kept twice as long as telemetry
    n += db.query(AuditLog).filter(AuditLog.timestamp < cutoff - timedelta(days=days)).delete(synchronize_session=False)
    db.commit()
    return n


def start() -> None:
    if scheduler.running:
        return
    scheduler.add_job(_job(endpoint_service.mark_offline_endpoints), "interval", minutes=5, id="offline")
    scheduler.add_job(_job(alert_service.run_escalations), "interval", minutes=5, id="escalations")
    scheduler.add_job(_job(report_service.run_due_reports), "interval", minutes=1, id="reports")
    scheduler.add_job(_job(policy_service.expire_exceptions), "interval", minutes=15, id="exceptions")
    scheduler.add_job(_job(expire_usb_allowlist), "interval", minutes=15, id="usb_allowlist")
    scheduler.add_job(_job(purge_old_data), "cron", hour=3, minute=0, id="purge")
    scheduler.add_job(_job(directory_service.sync_due), "interval", minutes=15, id="directory_sync")
    scheduler.start()
    logger.info("Background scheduler started")


def shutdown() -> None:
    if scheduler.running:
        scheduler.shutdown(wait=False)
