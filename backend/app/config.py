import secrets
from functools import lru_cache

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Values come from environment variables, or from .env at the repository root."""

    model_config = SettingsConfigDict(
        env_file=("../.env", ".env"), env_ignore_empty=True, extra="ignore"
    )

    environment: str = "local"
    # The default matches docker-compose.yml and scripts/pg.ps1.
    database_url: str = "postgresql+psycopg://freeday:freeday@127.0.0.1:5432/freeday"
    redis_url: str = "redis://127.0.0.1:6379/0"
    # The built React app. Set in the Docker image; unset in development, where Vite serves it.
    static_dir: str | None = None
    # Header in which the host's proxy puts the visitor's address, for rate limits (D37).
    # Only set it behind a proxy that overwrites it; unset, the connection address is used.
    client_ip_header: str | None = None
    # Signs the login token. Required outside local development.
    jwt_secret: SecretStr | None = None

    @model_validator(mode="after")
    def require_a_strong_secret(self):
        if self.jwt_secret is None and self.environment == "local":
            # No known default: a random key per process (restarting logs everyone out).
            self.jwt_secret = SecretStr(secrets.token_urlsafe(48))
        if self.jwt_secret is None or len(self.jwt_secret.get_secret_value()) < 32:
            raise ValueError("JWT_SECRET must be set to at least 32 characters")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
