"""Application settings loaded from environment variables."""

from __future__ import annotations

from datetime import timedelta
from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parents[2]
DEFAULT_DATABASE_PATH = BASE_DIR / "data" / "threat_dashboard.db"


class Settings(BaseSettings):
    """Application configuration with secure local defaults."""

    app_name: str = "Defensive Threat Dashboard"
    ui_title: str = "Defensive Threat Dashboard"
    app_env: str = "development"
    log_level: str = "INFO"

    database_url: str = Field(
        default=f"sqlite:///{DEFAULT_DATABASE_PATH.as_posix()}",
        description="SQLAlchemy database URL.",
    )
    cache_ttl_minutes: int = Field(default=60, ge=1, le=1440)
    refresh_interval_minutes: int = Field(default=60, ge=5, le=1440)
    scheduler_enabled: bool = False
    bootstrap_sample_data: bool = True
    include_sample_data: bool = True
    default_indicator_limit: int = Field(default=25, ge=5, le=100)
    request_timeout_seconds: float = Field(default=15.0, ge=1.0, le=60.0)

    sample_data_path: Path = Field(
        default=BASE_DIR / "sample_data" / "threat_indicators.json"
    )

    otx_api_key: SecretStr | None = None
    otx_base_url: str = "https://otx.alienvault.com"
    otx_pulse_limit: int = Field(default=10, ge=1, le=50)
    otx_max_pages: int = Field(default=1, ge=1, le=5)

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def cache_ttl(self) -> timedelta:
        """Return the cache TTL as a timedelta."""

        return timedelta(minutes=self.cache_ttl_minutes)

    @property
    def live_sources(self) -> list[str]:
        """Return enabled live-feed sources based on available credentials."""

        live_sources: list[str] = []
        if self.otx_api_key and self.otx_api_key.get_secret_value().strip():
            live_sources.append("otx")
        return live_sources

    @property
    def available_sources(self) -> list[str]:
        """Return every source the UI/API should describe."""

        return ["sample", "otx"]

    @property
    def enabled_sources(self) -> list[str]:
        """Return sources actively participating in refreshes."""

        sources: list[str] = []
        if self.include_sample_data:
            sources.append("sample")
        sources.extend(self.live_sources)
        return sources


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings."""

    return Settings()
