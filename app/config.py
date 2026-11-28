from __future__ import annotations

from pathlib import Path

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