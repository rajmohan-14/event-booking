"""Application configuration, read from environment variables (and ``backend/.env``).

Settings are passed explicitly into :func:`app.main.create_app` instead of being read from a
global at import time, so tests can build an app against the test database without
touching environment variables.
"""

import ipaddress
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal, Self
from urllib.parse import urlsplit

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
    # Origins besides our own that may send cookie-authenticated writes (ADR-023), e.g. the
    # Vite dev server's proxy, http://localhost:5173. Comma-separated in the environment.
    trusted_origins: Annotated[list[str], NoDecode] = []
    # The origin browsers use to reach the app, e.g. https://lumen.example.com. When set it
    # IS the app's own origin for the Origin checks, whatever the request's Host or scheme;
    # required in production, where the app usually sits behind a proxy (ADR-023).
    public_origin: str | None = None
    # Reverse proxies (IP addresses or networks) whose X-Forwarded-Proto and X-Forwarded-For
    # the app believes. Empty: forwarded headers are ignored. Comma-separated.
    trusted_proxies: Annotated[list[str], NoDecode] = []
    # The built React app (frontend/dist). When set, the API serves it on its own origin,
    # so the browser session needs no cross-site exceptions (ADR-023). Unset in local
    # development, where the Vite dev server serves the app.
    frontend_dist: Path | None = None

    @field_validator("database_url")
    @classmethod
    def _psycopg_driver(cls, value: str) -> str:
        """Hosting platforms (Render among them) hand out postgres:// or postgresql:// URLs,
        which SQLAlchemy reads as psycopg2. The installed driver is psycopg 3."""
        for prefix in ("postgresql://", "postgres://"):
            if value.startswith(prefix):
                return "postgresql+psycopg://" + value.removeprefix(prefix)
        return value

    @field_validator("frontend_dist", mode="before")
    @classmethod
    def _blank_frontend_dist_is_unset(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("frontend_dist")
    @classmethod
    def _a_built_frontend(cls, value: Path | None) -> Path | None:
        # Refuse to start rather than answer 404 for every page of a half-built deploy.
        if value is not None and not (value / "index.html").is_file():
            raise ValueError(f"FRONTEND_DIST must be a built frontend with an index.html: {value}")
        return value

    @field_validator("trusted_origins", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            # An origin never ends in "/", but a configured one easily might.
            return [o.strip().rstrip("/") for o in value.split(",") if o.strip()]
        return value

    @field_validator("public_origin", mode="before")
    @classmethod
    def _blank_public_origin_is_unset(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value.strip() if isinstance(value, str) else value

    @field_validator("public_origin")
    @classmethod
    def _bare_origin(cls, value: str | None) -> str | None:
        """Scheme, host and optional port; nothing else. Returned in canonical form."""
        if value is None:
            return None
        problem = "PUBLIC_ORIGIN must be an origin like https://lumen.example.com"
        try:
            parts = urlsplit(value)
            port = parts.port  # raises for an invalid port
        except ValueError as exc:
            raise ValueError(problem) from exc
        if (
            parts.scheme not in ("http", "https")
            or not parts.hostname
            or parts.path.rstrip("/")
            or parts.query
            or parts.fragment
            or "?" in value
            or "#" in value
            or parts.username is not None
            or parts.password is not None
        ):
            raise ValueError(problem)
        host = f"[{parts.hostname}]" if ":" in parts.hostname else parts.hostname
        return f"{parts.scheme}://{host}" + (f":{port}" if port is not None else "")

    @field_validator("trusted_proxies", mode="before")
    @classmethod
    def _split_proxies(cls, value: object) -> object:
        if isinstance(value, str):
            return [entry.strip() for entry in value.split(",") if entry.strip()]
        return value

    @field_validator("trusted_proxies")
    @classmethod
    def _addresses_only(cls, value: list[str]) -> list[str]:
        # No "*" and no host names: trusting everyone lets any client claim to be HTTPS,
        # and a name can be re-pointed.
        for entry in value:
            try:
                ipaddress.ip_network(entry, strict=False)
            except ValueError as exc:
                raise ValueError(
                    f"TRUSTED_PROXIES entries must be IP addresses or networks, not {entry!r}"
                ) from exc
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

    @model_validator(mode="after")
    def _public_origin_in_production(self) -> Self:
        if self.environment != "production":
            return self
        if self.public_origin is None:
            raise ValueError(
                "PUBLIC_ORIGIN must be set in production (e.g. https://lumen.example.com)"
            )
        if not self.public_origin.startswith("https://"):
            raise ValueError("PUBLIC_ORIGIN must use https in production")
        return self


@lru_cache
def get_settings() -> Settings:
    """Settings for the running process, read once."""
    return Settings()
