from __future__ import annotations

import os
from pathlib import Path

from app.config import settings

_PREFIX = "enc:"
_KEY_FILE: Path = settings.data_dir / ".secret.key"
_fernet = None


def _load_key() -> bytes:
    env = os.environ.get("DATA_KEY", "").strip()
    if env:
        return env.encode("utf-8")
    if _KEY_FILE.exists():
        return _KEY_FILE.read_bytes().strip()
    from cryptography.fernet import Fernet

    key = Fernet.generate_key()
    _KEY_FILE.write_bytes(key)
    try:
        os.chmod(_KEY_FILE, 0o600)
    except OSError:
        pass
    return key


def _get():
    global _fernet
    if _fernet is None:
        from cryptography.fernet import Fernet

        _fernet = Fernet(_load_key())
    return _fernet


def encrypt_text(text: str) -> str:
    if not text or text.startswith(_PREFIX):
        return text
    return _PREFIX + _get().encrypt(text.encode("utf-8")).decode("ascii")


def decrypt_text(text: str) -> str:
    if not text or not text.startswith(_PREFIX):
        return text
    return _get().decrypt(text[len(_PREFIX):].encode("ascii")).decode("utf-8")


def mask_email(value: str) -> str:
    if not value:
        return ""
    if "@" not in value:
        return "***"
    name, domain = value.split("@", 1)
    return (name[:1] + "***@" + domain) if name else "***@" + domain


def mask_phone(value: str) -> str:
    if not value:
        return ""
    if len(value) >= 7:
        return value[:3] + "****" + value[-4:]
    return "***"