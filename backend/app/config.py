"""Application settings with development, testing and production profiles.

The profile is chosen with the APP_ENV environment variable
(development | testing | production). Any field can be overridden by an
environment variable of the same name or by a line in the .env file.
"""
from functools import lru_cache
from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

Environment = Literal["development", "testing", "production"]

_PROFILE_DEFAULTS: dict[str, dict[str, object]] = {
    "development": {
        "debug": True,
        "log_level": "DEBUG",
        "database_url": "sqlite:///./data/dev.db",
    },
    "testing": {
        "debug": False,
        "log_level": "WARNING",
        "database_url": "sqlite:///:memory:",
    },
    "production": {
        "debug": False,
        "log_level": "INFO",
        # No default: production must set DATABASE_URL explicitly.
        "database_url": None,
    },
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: Environment = "development"
    app_name: str = "P&ID Intelligent Instrument Index"
    app_version: str = "0.1.0"

    debug: bool | None = None
    log_level: str | None = None
    database_url: str | None = None
    storage_dir: str = "./data/files"

    @model_validator(mode="after")
    def _apply_profile(self) -> "Settings":
        for field, default in _PROFILE_DEFAULTS[self.app_env].items():
            if getattr(self, field) is None:
                setattr(self, field, default)
        if self.app_env == "production" and not self.database_url:
            raise ValueError("DATABASE_URL must be set when APP_ENV=production")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
