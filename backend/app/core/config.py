"""Application settings, loaded from environment variables prefixed with ``CS_``."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="CS_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    environment: Literal["development", "test", "production"] = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    # SecretStr keeps the password out of reprs and logs.
    database_url: SecretStr = Field(
        default=SecretStr(
            "postgresql+psycopg://codesentinel:codesentinel@localhost:5432/codesentinel"
        )
    )

    # Sessions (ADR-0004)
    session_cookie_name: str = "cs_session"
    csrf_cookie_name: str = "cs_csrf"
    csrf_header_name: str = "X-CSRF-Token"
    session_absolute_ttl_hours: int = Field(default=168, ge=1, le=720)
    session_idle_ttl_minutes: int = Field(default=720, ge=5, le=10080)
    cookie_secure: bool = True

    @property
    def is_production(self) -> bool:
        return self.environment == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()
