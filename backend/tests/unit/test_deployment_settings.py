"""Settings that deployment needs: the hosting platform's database URL and FRONTEND_DIST."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from app.core.config import Settings


@pytest.mark.parametrize(
    "given",
    [
        "postgresql://lumen:pw@dpg-abc123-a/event_booking",
        "postgres://lumen:pw@dpg-abc123-a/event_booking",
    ],
)
def test_a_plain_postgres_url_uses_the_installed_psycopg_driver(given: str) -> None:
    # Hosting platforms (Render among them) hand out postgresql:// or postgres:// URLs.
    # SQLAlchemy reads those as psycopg2, which is not installed; the app uses psycopg 3.
    settings = Settings(_env_file=None, database_url=given)
    assert settings.database_url == "postgresql+psycopg://lumen:pw@dpg-abc123-a/event_booking"


def test_an_explicit_driver_is_kept() -> None:
    url = "postgresql+psycopg://postgres:postgres@localhost:5433/event_booking"
    assert Settings(_env_file=None, database_url=url).database_url == url


def test_frontend_dist_is_unset_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("FRONTEND_DIST", raising=False)
    assert Settings(_env_file=None).frontend_dist is None


def test_a_blank_frontend_dist_means_unset(monkeypatch: pytest.MonkeyPatch) -> None:
    # .env.example ships FRONTEND_DIST= (blank) for local development.
    monkeypatch.setenv("FRONTEND_DIST", "  ")
    assert Settings(_env_file=None).frontend_dist is None


def test_frontend_dist_accepts_a_build_folder(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    (tmp_path / "index.html").write_text("<!doctype html>")
    monkeypatch.setenv("FRONTEND_DIST", str(tmp_path))
    assert Settings(_env_file=None).frontend_dist == tmp_path


def test_frontend_dist_without_index_html_stops_the_app_at_startup(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # Failing at startup beats serving 404s for every page of a half-built deploy.
    monkeypatch.setenv("FRONTEND_DIST", str(tmp_path))
    with pytest.raises(ValidationError, match="index.html"):
        Settings(_env_file=None)


def test_a_missing_frontend_dist_folder_stops_the_app_at_startup(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("FRONTEND_DIST", str(tmp_path / "does-not-exist"))
    with pytest.raises(ValidationError, match="index.html"):
        Settings(_env_file=None)
