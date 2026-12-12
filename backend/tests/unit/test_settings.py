"""Configuration safety rules for the JWT secret (ADR-020)."""

from typing import Literal, TypedDict, Unpack

import pytest
from pydantic import ValidationError

from app.core.config import Settings

STRONG_SECRET = "a-production-secret-that-is-long-enough-1234"
PUBLIC_ORIGIN = "https://lumen.example.com"


@pytest.fixture(autouse=True)
def _a_public_origin(monkeypatch: pytest.MonkeyPatch) -> None:
    """Production requires PUBLIC_ORIGIN, so every test here has one unless it removes it."""
    monkeypatch.setenv("PUBLIC_ORIGIN", PUBLIC_ORIGIN)


class _Overrides(TypedDict, total=False):
    """The settings these tests set. Anything not given is read as the app would read it."""

    environment: Literal["development", "test", "production"]
    jwt_secret: str


def _settings(**values: Unpack[_Overrides]) -> Settings:
    return Settings(_env_file=None, **values)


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


def test_session_cookies_are_secure_by_default() -> None:
    assert _settings().cookie_secure is True


def test_production_refuses_insecure_session_cookies(monkeypatch: pytest.MonkeyPatch) -> None:
    # Over plain HTTP the session cookie would be sent in clear text.
    monkeypatch.setenv("COOKIE_SECURE", "false")

    with pytest.raises(ValidationError, match="COOKIE_SECURE"):
        _settings(environment="production", jwt_secret=STRONG_SECRET)


def test_development_may_turn_secure_cookies_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("COOKIE_SECURE", "false")

    assert _settings(environment="development").cookie_secure is False


# --- Public origin and trusted proxies (ADR-023) ----------------------------------------


def test_production_requires_a_public_origin(monkeypatch: pytest.MonkeyPatch) -> None:
    # Behind a proxy the app cannot reliably tell its public origin from the request, and
    # the Origin checks depend on it, so production must state it.
    monkeypatch.delenv("PUBLIC_ORIGIN")

    with pytest.raises(ValidationError, match="PUBLIC_ORIGIN"):
        _settings(environment="production", jwt_secret=STRONG_SECRET)


def test_development_may_leave_the_public_origin_unset(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("PUBLIC_ORIGIN")

    _settings(environment="development")  # does not raise


@pytest.mark.parametrize(
    "value",
    [
        "lumen.example.com",  # no scheme
        "https://lumen.example.com/app",  # a path
        "https://lumen.example.com?next=/",  # a query
        "https://lumen.example.com#top",  # a fragment
        "https://user@lumen.example.com",  # credentials
        "ftp://lumen.example.com",  # not HTTP(S)
        "https://",  # no host
    ],
)
def test_a_malformed_public_origin_is_refused(monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    monkeypatch.setenv("PUBLIC_ORIGIN", value)

    with pytest.raises(ValidationError, match="PUBLIC_ORIGIN"):
        _settings(environment="development")


def test_production_requires_an_https_public_origin(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PUBLIC_ORIGIN", "http://lumen.example.com")

    with pytest.raises(ValidationError, match="PUBLIC_ORIGIN"):
        _settings(environment="production", jwt_secret=STRONG_SECRET)


@pytest.mark.parametrize(
    "value",
    ["http://localhost:8000", "https://lumen.example.com/", "https://LUMEN.example.com:8443"],
)
def test_a_well_formed_public_origin_is_accepted(
    monkeypatch: pytest.MonkeyPatch, value: str
) -> None:
    monkeypatch.setenv("PUBLIC_ORIGIN", value)

    _settings(environment="development")  # does not raise


@pytest.mark.parametrize(
    "value",
    [
        "*",  # "trust everyone" would let any client set X-Forwarded-Proto
        "10.0.0.1, *",
        "proxy.internal",  # names can be re-pointed; only addresses
        "10.0.0.0/33",
    ],
)
def test_trusted_proxies_must_be_ip_addresses_or_networks(
    monkeypatch: pytest.MonkeyPatch, value: str
) -> None:
    monkeypatch.setenv("TRUSTED_PROXIES", value)

    with pytest.raises(ValidationError, match="TRUSTED_PROXIES"):
        _settings(environment="development")


def test_trusted_proxies_accept_addresses_and_networks(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TRUSTED_PROXIES", "10.0.0.0/8, 192.168.1.10, ::1")

    _settings(environment="development")  # does not raise


def test_a_blank_public_origin_counts_as_unset(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PUBLIC_ORIGIN", "   ")

    assert _settings(environment="development").public_origin is None


def test_a_public_origin_with_an_invalid_port_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PUBLIC_ORIGIN", "https://lumen.example.com:99999")

    with pytest.raises(ValidationError, match="PUBLIC_ORIGIN"):
        _settings(environment="development")
