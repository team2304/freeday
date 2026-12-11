from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Values come from environment variables, or from .env at the repository root."""

    model_config = SettingsConfigDict(
        env_file=("../.env", ".env"), env_ignore_empty=True, extra="ignore"
    )

    environment: str = "local"
    # The default matches docker-compose.yml and scripts/pg.ps1.
    database_url: str = "postgresql+psycopg://freeday:freeday@127.0.0.1:5432/freeday"


@lru_cache
def get_settings() -> Settings:
    return Settings()
