"""Application settings, read from environment variables and the root .env file."""

from functools import lru_cache
from pathlib import Path
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL

REPO_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=REPO_ROOT / ".env", env_file_encoding="utf-8", extra="ignore"
    )

    app_env: Literal["development", "test", "production"] = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    log_format: Literal["console", "json"] = "console"
    api_host: str = "127.0.0.1"
    api_port: int = 8000
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    # Names under which this API may be reached. Refusing others stops a hostile website from
    # pointing its own name at this computer and reading the answers.
    allowed_hosts: str = "127.0.0.1,localhost"
    business_timezone: str = "Asia/Kolkata"

    postgres_host: str = "127.0.0.1"
    postgres_port: int = 5433
    postgres_db: str = "shramii"
    postgres_user: str = "shramii"
    # No default on purpose: a missing password must stop the app, not fall back to a known one.
    postgres_password: SecretStr = Field(min_length=1)

    # The URI contains the password, so it is a secret and has no default either.
    mongodb_uri: SecretStr = Field(min_length=1)
    mongodb_db: str = "shramii"

    llm_provider: str = ""
    llm_model: str = ""
    llm_api_key: SecretStr = SecretStr("")
    langsmith_tracing: bool = False
    langsmith_api_key: SecretStr = SecretStr("")
    langsmith_project: str = "shramii-ai"

    @field_validator("business_timezone")
    @classmethod
    def _timezone_exists(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (KeyError, ValueError) as exc:
            raise ValueError(f"unknown time zone: {value}") from exc
        return value

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.business_timezone)

    @property
    def cors_origin_list(self) -> list[str]:
        return _split(self.cors_origins)

    @property
    def allowed_host_list(self) -> list[str]:
        return _split(self.allowed_hosts)

    @property
    def postgres_url(self) -> URL:
        return URL.create(
            "postgresql+psycopg",
            username=self.postgres_user,
            password=self.postgres_password.get_secret_value(),
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
        )

    @property
    def llm_configured(self) -> bool:
        return bool(self.llm_provider and self.llm_api_key.get_secret_value())

    @property
    def langsmith_configured(self) -> bool:
        return self.langsmith_tracing and bool(self.langsmith_api_key.get_secret_value())


def _split(value: str) -> list[str]:
    return [part.strip() for part in value.split(",") if part.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
