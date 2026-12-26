from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="FIN_", env_file=".env", extra="ignore")

    database_url: str  # postgresql+psycopg://user:pass@host/db
    environment: Literal["production", "demo"] = "production"
    cookie_secure: bool = True
    session_hours: int = 8
    max_upload_mb: int = 20
    max_rows: int = 50_000
    max_failed_logins: int = 5
    lockout_minutes: int = 15
    desktop: bool = False  # the installed Windows program: one computer, loopback only
    static_dir: str | None = None  # serve the built interface from here when no web server is in front


@lru_cache
def get_settings() -> Settings:
    return Settings()
