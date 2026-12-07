import ipaddress
import re
from typing import Optional

PASSWORD_MIN_LENGTH = 12
MAC_RE = re.compile(r"^([0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}$")
HEX4_RE = re.compile(r"^[0-9A-Fa-f]{4}$")
COMPUTER_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9\-_.]{0,99}$")


def validate_password_strength(password: str) -> str:
    errors = []
    if len(password) < PASSWORD_MIN_LENGTH:
        errors.append(f"at least {PASSWORD_MIN_LENGTH} characters")
    if not re.search(r"[A-Z]", password):
        errors.append("an uppercase letter")
    if not re.search(r"[a-z]", password):
        errors.append("a lowercase letter")
    if not re.search(r"\d", password):
        errors.append("a digit")
    if not re.search(r"[^A-Za-z0-9]", password):
        errors.append("a special character")
    if errors:
        raise ValueError("Password must contain " + ", ".join(errors))
    return password


def is_valid_ip(value: Optional[str]) -> bool:
    if not value:
        return False
    try:
        ipaddress.ip_address(value)
        return True
    except ValueError:
        return False


def normalize_mac(value: Optional[str]) -> Optional[str]:
    if not value:
        return None
    if not MAC_RE.match(value):
        return None
    return value.replace("-", ":").upper()


def is_valid_computer_name(value: str) -> bool:
    return bool(COMPUTER_NAME_RE.match(value or ""))


def normalize_usb_id(value: Optional[str]) -> Optional[str]:
    """Vendor/product IDs arrive as '0781', '0x0781' or 'VID_0781'; store as upper 4-hex."""
    if not value:
        return None
    v = value.upper().replace("0X", "").replace("VID_", "").replace("PID_", "")
    return v if HEX4_RE.match(v) else None


def validate_cron(expr: str) -> bool:
    parts = expr.split()
    return len(parts) == 5
