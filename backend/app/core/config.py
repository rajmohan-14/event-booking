"""Application configuration, read from environment variables (and ``backend/.env``).

Settings are passed explicitly into :func:`app.main.create_app` instead of being read from a
global at import time, so tests can build an app against the test database without
touching environment variables.
"""

from functools import lru_cache
from typing import Annotated, Literal, Self

from pydantic import SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

# Lets the project run out of the box in development and tests. Refused in production.
DEVELOPMENT_JWT_SECRET = "development-only-secret-do-not-use-in-production"
MIN_JWT_SECRET_LENGTH = 32


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Event Booking API"
    environment: Literal["development", "test", "production"] = "development"
    log_level: str = "INFO"

    database_url: str = "postgresql+psycopg://postgres:postgres@localhost:5433/event_booking"
    db_pool_size: int = 10
    db_max_overflow: int = 10
    db_connect_timeout_seconds: int = 5

    # HS256 signing key (ADR-020). SecretStr keeps it out of logs and reprs.
    jwt_secret: SecretStr = SecretStr(DEVELOPMENT_JWT_SECRET)
    access_token_ttl_minutes: int = 60
    # Session cookies are Secure (HTTPS only) unless turned off for local plain-HTTP
    # development (ADR-023). Production refuses to turn it off.
    cookie_secure: bool = True

    # NoDecode: read the raw env string ("a,b") and split it ourselves, instead of JSON.
    cors_origins: Annotated[list[str], NoDecode] = ["http://localhost:5173"]
    # Origins besides our own that may send cookie-authenticated writes (ADR-023), e.g. the
    # Vite dev server's proxy, http://localhost:5173. Comma-separated in the environment.
    trusted_origins: Annotated[list[str], NoDecode] = []

    @field_validator("cors_origins", "trusted_origins", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            # An origin never ends in "/", but a configured one easily might.
            return [o.strip().rstrip("/") for o in value.split(",") if o.strip()]
        return value

    @field_validator("jwt_secret")
    @classmethod
    def _secret_long_enough(cls, value: SecretStr) -> SecretStr:
        if len(value.get_secret_value()) < MIN_JWT_SECRET_LENGTH:
            raise ValueError(f"JWT_SECRET must be at least {MIN_JWT_SECRET_LENGTH} characters")
        return value

    @model_validator(mode="after")
    def _real_secret_in_production(self) -> Self:
        if (
            self.environment == "production"
            and self.jwt_secret.get_secret_value() == DEVELOPMENT_JWT_SECRET
        ):
            raise ValueError(
                "JWT_SECRET must be set to a real secret in production "
                "(e.g. `python -c 'import secrets; print(secrets.token_urlsafe(48))'`)"
            )
        return self

    @model_validator(mode="after")
    def _secure_cookies_in_production(self) -> Self:
        if self.environment == "production" and not self.cookie_secure:
            raise ValueError("COOKIE_SECURE cannot be false in production")
        return self


@lru_cache
def get_settings() -> Settings:
    """Settings for the running process, read once."""
    return Settings()
