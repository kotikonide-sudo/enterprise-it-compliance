import logging
import logging.handlers
import smtplib
import socket
from email.message import EmailMessage
from typing import List, Optional
from sqlalchemy.orm import Session
from models.integration import Integration
from services import settings_service
from utils.encryption import decrypt_config

logger = logging.getLogger(__name__)


def _integration(db: Session, integration_type: str) -> Optional[dict]:
    row = (db.query(Integration)
           .filter(Integration.integration_type == integration_type, Integration.is_enabled == True)
           .first())
    return decrypt_config(row.config) if row else None


def send_email(db: Session, recipients: List[str], subject: str, body: str,
               attachment: Optional[tuple] = None) -> bool:
    """attachment = (filename, bytes, mime_type)"""
    cfg = _integration(db, "email")
    if not cfg or not recipients:
        logger.info("Email not sent (integration disabled or no recipients): %s", subject)
        return False

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = cfg.get("from_address", "compliance@localhost")
    msg["To"] = ", ".join(recipients)
    msg.set_content(body)
    if attachment:
        filename, content, mime = attachment
        maintype, subtype = mime.split("/", 1)
        msg.add_attachment(content, maintype=maintype, subtype=subtype, filename=filename)

    try:
        host, port = cfg.get("smtp_host", "localhost"), int(cfg.get("smtp_port", 587))
        smtp_cls = smtplib.SMTP_SSL if cfg.get("use_ssl") else smtplib.SMTP
        with smtp_cls(host, port, timeout=15) as smtp:
            if cfg.get("use_tls", True) and not cfg.get("use_ssl"):
                smtp.starttls()
            if cfg.get("smtp_username"):
                smtp.login(cfg["smtp_username"], cfg.get("smtp_password", ""))
            smtp.send_message(msg)
        return True
    except (smtplib.SMTPException, OSError):
        logger.exception("Failed to send email: %s", subject)
        return False


def send_syslog(db: Session, message: str, severity: str = "info") -> bool:
    cfg = _integration(db, "syslog")
    if not cfg:
        return False
    try:
        protocol = socket.SOCK_STREAM if cfg.get("protocol", "udp").lower() == "tcp" else socket.SOCK_DGRAM
        handler = logging.handlers.SysLogHandler(address=(cfg.get("host", "localhost"), int(cfg.get("port", 514))),
                                                 socktype=protocol)
        level = {"critical": logging.CRITICAL, "high": logging.ERROR, "medium": logging.WARNING}.get(severity, logging.INFO)
        record = logging.LogRecord("it-compliance", level, __file__, 0, message, None, None)
        handler.emit(record)
        handler.close()
        return True
    except OSError:
        logger.exception("Failed to send syslog message")
        return False


def notify_alert(db: Session, alert) -> None:
    """Fan out a new alert to configured channels. Never raises."""
    summary = f"[{alert.severity.upper()}] {alert.title}"
    try:
        send_syslog(db, f"alert_id={alert.id} type={alert.alert_type} endpoint_id={alert.endpoint_id} {summary}",
                    alert.severity)
        if alert.severity in ("critical", "high") and settings_service.get_setting(db, "alert_email_enabled"):
            recipients = settings_service.get_setting(db, "alert_email_recipients") or []
            body = (f"{summary}\n\n{alert.description or ''}\n\n"
                    f"Alert ID: {alert.id}\nEndpoint ID: {alert.endpoint_id}\nCreated: {alert.created_at}")
            send_email(db, recipients, summary, body)
    except Exception:
        logger.exception("Alert notification failed for alert %s", alert.id)
