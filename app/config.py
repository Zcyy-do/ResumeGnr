from __future__ import annotations

import hashlib
import hmac
import time
from pathlib import Path
from urllib.parse import quote

from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    maas_base_url: str = ""
    maas_api_key: str = ""
    maas_model: str = "deepseek-v3"
    maas_path: str = "/chat/completions"
    maas_timeout: int = 40

    output_dir: Path = ROOT_DIR / "outputs"
    data_dir: Path = ROOT_DIR / "data"
    template_dir: Path = ROOT_DIR / "templates"
    soffice_bin: str = "/usr/local/bin/soffice"
    pdf_engine: str = "auto"

    ats_threshold: int = 72
    max_iterations: int = 2
    default_template: str = "modern"
    auth_token: str = ""


settings = Settings()
settings.output_dir.mkdir(parents=True, exist_ok=True)
settings.data_dir.mkdir(parents=True, exist_ok=True)

FILE_URL_TTL = 600


def _file_signature(name: str, expires: int) -> str:
    message = f"{name}:{expires}".encode("utf-8")
    return hmac.new(settings.auth_token.encode("utf-8"), message, hashlib.sha256).hexdigest()


def signed_file_url(name: str) -> str:
    if not settings.auth_token:
        return f"/files/{quote(name)}"
    expires = int(time.time()) + FILE_URL_TTL
    return f"/files/{quote(name)}?exp={expires}&sig={_file_signature(name, expires)}"


def verify_file_signature(name: str, exp: str | None, sig: str | None) -> bool:
    if not exp or not sig:
        return False
    try:
        expires = int(exp)
    except (TypeError, ValueError):
        return False
    if expires < int(time.time()):
        return False
    return hmac.compare_digest(sig, _file_signature(name, expires))