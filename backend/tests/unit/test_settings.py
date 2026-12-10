"""Configuration safety rules for the JWT secret (ADR-020)."""

import pytest
from pydantic import ValidationError

from app.core.config import Settings

STRONG_SECRET = "a-production-secret-that-is-long-enough-1234"


def _settings(**values: object) -> Settings:
    return Settings(_env_file=None, **values)  # type: ignore[call-arg]


def test_access_tokens_last_sixty_minutes_by_default() -> None:
    assert _settings().access_token_ttl_minutes == 60


def test_development_runs_with_the_built_in_secret() -> None:
    settings = _settings(environment="development")

    assert len(settings.jwt_secret.get_secret_value()) >= 32


def test_production_refuses_the_built_in_development_secret() -> None:
    with pytest.raises(ValidationError, match="JWT_SECRET"):
        _settings(environment="production")


def test_production_accepts_a_real_secret() -> None:
    settings = _settings(environment="production", jwt_secret=STRONG_SECRET)

    assert settings.jwt_secret.get_secret_value() == STRONG_SECRET


def test_short_secret_is_refused_in_any_environment() -> None:
    with pytest.raises(ValidationError, match="32"):
        _settings(environment="development", jwt_secret="too-short")


def test_secret_is_hidden_when_settings_are_printed() -> None:
    settings = _settings(environment="production", jwt_secret=STRONG_SECRET)

    assert STRONG_SECRET not in repr(settings)
