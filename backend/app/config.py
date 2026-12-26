"""Einstellungen aus Umgebungsvariablen."""

import ipaddress
from pathlib import Path
from urllib.parse import urlsplit

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_ignore_empty=True)

    app_url: str = "http://localhost:3003"
    data_dir: Path = Path("/data")
    static_dir: Path = Path("/app/static")
    port: int = Field(3003, ge=1, le=65535)
    max_upload_mb: int = Field(200, ge=1)
    trusted_proxies: str = ""

    @field_validator("app_url")
    @classmethod
    def check_app_url(cls, value: str) -> str:
        parts = urlsplit(value.strip())
        if parts.scheme not in ("http", "https") or not parts.hostname:
            raise ValueError("APP_URL muss eine Adresse wie https://wiki.example.de sein")
        return value.strip().rstrip("/")

    @field_validator("trusted_proxies")
    @classmethod
    def check_trusted_proxies(cls, value: str) -> str:
        entries = [entry.strip() for entry in value.split(",") if entry.strip()]
        for entry in entries:
            try:
                ipaddress.ip_network(entry, strict=False)
            except ValueError:
                raise ValueError(
                    f"TRUSTED_PROXIES: '{entry}' ist keine IP-Adresse und kein Netz"
                ) from None
        return ",".join(entries)

    @property
    def database_path(self) -> Path:
        return self.data_dir / "db" / "wiki.sqlite3"

    @property
    def backup_dir(self) -> Path:
        return self.data_dir / "backups"
