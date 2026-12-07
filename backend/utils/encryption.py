import base64
import hashlib
from typing import Any
from cryptography.fernet import Fernet, InvalidToken
from config import settings

# Keys in integration configs that must never be stored or returned in clear text
SECRET_FIELDS = {"password", "bind_password", "client_secret", "api_key", "token", "smtp_password", "secret"}
ENC_PREFIX = "enc:"
MASK = "********"


def _fernet() -> Fernet:
    key = base64.urlsafe_b64encode(hashlib.sha256(settings.SECRET_KEY.encode()).digest())
    return Fernet(key)


def encrypt_value(value: str) -> str:
    return ENC_PREFIX + _fernet().encrypt(value.encode()).decode()


def decrypt_value(value: str) -> str:
    if not isinstance(value, str) or not value.startswith(ENC_PREFIX):
        return value
    try:
        return _fernet().decrypt(value[len(ENC_PREFIX):].encode()).decode()
    except InvalidToken:
        return ""


def encrypt_config(config: dict, existing: dict | None = None) -> dict:
    """Encrypt secret fields. A masked value from the UI means 'keep the stored secret'."""
    existing = existing or {}
    out: dict[str, Any] = {}
    for k, v in (config or {}).items():
        if k in SECRET_FIELDS and isinstance(v, str) and v:
            if v == MASK:
                out[k] = existing.get(k, "")
            elif v.startswith(ENC_PREFIX):
                out[k] = v
            else:
                out[k] = encrypt_value(v)
        else:
            out[k] = v
    return out


def decrypt_config(config: dict) -> dict:
    return {k: decrypt_value(v) if k in SECRET_FIELDS else v for k, v in (config or {}).items()}


def mask_config(config: dict) -> dict:
    return {k: (MASK if k in SECRET_FIELDS and v else v) for k, v in (config or {}).items()}
