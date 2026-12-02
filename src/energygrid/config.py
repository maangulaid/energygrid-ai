"""Typed runtime configuration loaded from environment variables / .env."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings. Secrets are SecretStr so they never appear in logs/reprs."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    eia_api_key: SecretStr | None = Field(default=None, alias="EIA_API_KEY")
    noaa_token: SecretStr | None = Field(default=None, alias="NOAA_TOKEN")

    database_url: str = Field(
        default="postgresql+psycopg://energygrid:change-me-locally@localhost:5432/energygrid",
        alias="DATABASE_URL",
    )
    api_database_url: str | None = Field(default=None, alias="API_DATABASE_URL")
    mlflow_tracking_uri: str = Field(default="http://localhost:5000", alias="MLFLOW_TRACKING_URI")

    raw_dir: Path = Field(default=Path("./data/raw"), alias="ENERGYGRID_RAW_DIR")
    default_region: str = Field(default="ERCO", alias="ENERGYGRID_DEFAULT_REGION")
    issue_hour_local: int = Field(default=9, ge=0, le=23, alias="ENERGYGRID_ISSUE_HOUR_LOCAL")
    log_level: str = Field(default="INFO", alias="ENERGYGRID_LOG_LEVEL")

    http_timeout_s: float = 60.0
    http_max_retries: int = 5


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
