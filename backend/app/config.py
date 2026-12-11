import secrets
from functools import lru_cache
from typing import Annotated, Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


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
    # Codes that grant live extraction (D54). Env INVITE_CODES, comma separated.
    # NoDecode: read the variable as plain text, not JSON. Kept out of repr and logs.
    invite_codes: Annotated[list[str], NoDecode, Field(repr=False)] = []
    # Who reads the PDFs (D57). Unset: the fake locally, Gemini anywhere else.
    extraction_provider: Literal["fake", "gemini"] | None = None
    # Local only: makes the fake provider slow, to kill a worker mid-job (crash drill).
    fake_provider_delay_seconds: float = Field(default=0, ge=0, le=600)
    # From AI Studio. Unset: live extraction is off and upload answers 503 (D57).
    gemini_api_key: SecretStr | None = None
    gemini_model: str = "gemini-3.5-flash-lite"

    @field_validator("invite_codes", mode="before")
    @classmethod
    def split_codes(cls, value: object) -> object:
        if isinstance(value, str):
            return [code.strip() for code in value.split(",") if code.strip()]
        return value

    @model_validator(mode="after")
    def require_a_strong_secret(self):
        if self.jwt_secret is None and self.environment == "local":
            # No known default: a random key per process (restarting logs everyone out).
            self.jwt_secret = SecretStr(secrets.token_urlsafe(48))
        if self.jwt_secret is None or len(self.jwt_secret.get_secret_value()) < 32:
            raise ValueError("JWT_SECRET must be set to at least 32 characters")
        return self

    @model_validator(mode="after")
    def keep_fake_data_local(self):
        local = self.environment == "local"
        if self.extraction_provider is None:
            self.extraction_provider = "fake" if local else "gemini"
        if self.extraction_provider == "fake" and not local:
            # Fake data must never reach a real user.
            raise ValueError("EXTRACTION_PROVIDER=fake is only allowed when ENVIRONMENT=local")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
