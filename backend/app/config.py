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
    processing_memory_mb: int = Field(2048, ge=256)
    processing_timeout_minutes: int = Field(120, ge=1)
    worker_enabled: bool = True

    @field_validator("app_url")
    @classmethod
    def check_app_url(cls, value: str) -> str:
        parts = urlsplit(value.strip())
        if parts.scheme not in ("http", "https") or not parts.hostname:
            raise ValueError("APP_URL muss eine Adresse wie https://wiki.example.de sein")
        if parts.path not in ("", "/") or parts.query or parts.fragment:
            raise ValueError(
                "APP_URL darf keinen Pfad enthalten: die App braucht eine eigene Domain"
            )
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
    def origin(self) -> str:
        """So wie der Browser die Adresse meldet, ohne Pfad und Standard-Port."""
        parts = urlsplit(self.app_url)
        default = {"http": 80, "https": 443}[parts.scheme]
        host = f"[{parts.hostname}]" if ":" in parts.hostname else parts.hostname
        port = "" if parts.port in (None, default) else f":{parts.port}"
        return f"{parts.scheme}://{host}{port}"

    @property
    def rp_id(self) -> str:
        """Die Domain, an die Passkeys gebunden sind."""
        return urlsplit(self.app_url).hostname

    @property
    def secure_cookies(self) -> bool:
        return urlsplit(self.app_url).scheme == "https"

    @property
    def database_path(self) -> Path:
        return self.data_dir / "db" / "wiki.sqlite3"

    def file_path(self, sha256: str) -> Path:
        """Die hochgeladene Originaldatei."""
        return self.data_dir / "files" / f"{sha256}.pdf"

    def derived_path(self, version_id: int) -> Path:
        """Vorschaubild und Bildausschnitte: jederzeit aus dem Original neu erzeugbar."""
        return self.data_dir / "derived" / str(version_id)

    @property
    def backup_dir(self) -> Path:
        return self.data_dir / "backups"
