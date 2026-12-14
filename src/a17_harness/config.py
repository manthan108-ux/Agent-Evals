"""Application configuration loaded from environment variables."""

from functools import lru_cache

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed settings for the A17 service.

    Environment variables use the ``A17_`` prefix. Secrets should be supplied
    through the environment or a local .env file, never committed to Git.
    """

    model_config = SettingsConfigDict(
        env_prefix="A17_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "A17 Agent Evals"
    environment: str = "development"
    log_level: str = "INFO"
    port: int = Field(default=8000, ge=1, le=65535)
    database_url: str = "sqlite:///./data/a17.db"
    public_write_token: SecretStr | None = None
    llm_provider: str = "none"
    llm_model: str | None = None
    llm_api_key: SecretStr | None = None


@lru_cache
def get_settings() -> Settings:
    """Return one cached settings object for the running process."""

    return Settings()
