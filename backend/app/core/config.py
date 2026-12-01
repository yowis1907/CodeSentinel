"""Application settings, loaded from environment variables prefixed with ``CS_``."""

import tempfile
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import AnyHttpUrl, Field, SecretStr, field_validator, model_validator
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

    # Broker and rate-limit store (ADR-0003, ADR-0010)
    redis_url: SecretStr = Field(default=SecretStr("redis://localhost:6379/0"))

    # GitHub access. A token only raises API rate limits; it needs no scopes.
    github_token: SecretStr | None = None

    # Ingestion limits (docs/REQUIREMENTS.md, ADR-0005)
    max_repo_size_kb: int = Field(default=200_000, ge=1)
    max_download_bytes: int = Field(default=200 * 1024 * 1024, ge=1)
    max_extracted_bytes: int = Field(default=500 * 1024 * 1024, ge=1)
    max_extracted_files: int = Field(default=20_000, ge=1)
    max_analyzed_file_bytes: int = Field(default=1024 * 1024, ge=1)
    workspace_root: Path = Field(
        default_factory=lambda: Path(tempfile.gettempdir()) / "codesentinel-workspaces"
    )

    # Analyzers (ADR-0006)
    analyzer_mode: Literal["local", "isolated"] = "isolated"
    results_root: Path = Field(
        default_factory=lambda: Path(tempfile.gettempdir()) / "codesentinel-results"
    )
    analyzer_timeout_s: int = Field(default=180, ge=5)
    max_findings_per_analyzer: int = Field(default=2000, ge=1)
    # Extra directory searched for scanner binaries (e.g. gitleaks); PATH otherwise.
    scanner_bin_dir: Path | None = None

    # Scan jobs
    scan_soft_time_limit_s: int = Field(default=540, ge=10)
    scan_time_limit_s: int = Field(default=600, ge=15)
    max_active_scans_per_user: int = Field(default=2, ge=1)
    queued_scan_timeout_s: int = Field(default=3600, ge=60)

    # Rate limits: "<count>/<seconds>"
    rate_limit_login_ip: str = "20/300"
    rate_limit_login_account: str = "10/900"
    rate_limit_register_ip: str = "10/3600"
    rate_limit_admin_review: str = "30/60"
    pending_registration_ttl_days: int = Field(default=30, ge=1)
    smtp_host: str | None = None
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_user: str | None = None
    smtp_password: SecretStr | None = None
    smtp_from: str | None = None
    public_base_url: AnyHttpUrl = AnyHttpUrl("http://127.0.0.1:8080")
    rate_limit_scan_create_user: str = "20/3600"
    rate_limit_ai_review_user: str = "10/86400"
    rate_limit_finding_update_user: str = "60/60"
    rate_limit_download_user: str = "60/60"
    rate_limit_credential_change_user: str = "5/900"

    # Opt-in AI review (ADR-0007). Disabled unless an API key is configured.
    anthropic_api_key: SecretStr | None = None
    ai_model: str = "claude-opus-5-5"
    ai_effort: Literal["low", "medium", "high", "xhigh", "max"] = "high"
    ai_max_findings: int = Field(default=12, ge=1, le=50)
    ai_timeout_s: int = Field(default=300, ge=10)
    ai_max_output_tokens: int = Field(default=16000, ge=1000, le=64000)

    @property
    def ai_available(self) -> bool:
        return self.anthropic_api_key is not None

    @field_validator("github_token", "anthropic_api_key", "smtp_password", mode="before")
    @classmethod
    def _empty_token_is_none(cls, value: object) -> object:
        # Compose passes an empty string when a variable is unset; that means "none".
        if value is None or (isinstance(value, str) and not value.strip()):
            return None
        if isinstance(value, SecretStr) and not value.get_secret_value().strip():
            return None
        return value

    @field_validator("public_base_url")
    @classmethod
    def _public_base_url_has_no_credentials(cls, value: AnyHttpUrl) -> AnyHttpUrl:
        if value.username or value.password or value.query or value.fragment:
            raise ValueError("public base URL must not include credentials, a query, or a fragment")
        return value

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @model_validator(mode="after")
    def _production_requires_isolation(self) -> "Settings":
        if self.is_production and self.analyzer_mode != "isolated":
            raise ValueError("production requires isolated analyzers")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
