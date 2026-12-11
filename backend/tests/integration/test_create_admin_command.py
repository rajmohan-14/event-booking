"""`python -m app.cli create-admin`: the only way to create an administrator (ADR-020).

The password comes from the ADMIN_PASSWORD environment variable or an interactive prompt,
never a command-line argument, which would be saved in shell history.
"""

import getpass

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import cli
from app.core.config import Settings
from app.models import User
from tests.helpers import register

ADMIN_PASSWORD = "admin password 123"


def _run(settings: Settings, *args: str) -> int:
    return cli.main(["create-admin", *args], settings=settings)


def _user(db_session: Session, email: str) -> User | None:
    db_session.expire_all()
    return db_session.scalar(select(User).where(User.email == email))


def test_creates_an_admin_who_can_sign_in(
    settings: Settings,
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ADMIN_PASSWORD", ADMIN_PASSWORD)

    exit_code = _run(settings, "--email", " Admin@Example.com ", "--name", "Site Admin")

    assert exit_code == 0
    admin = _user(db_session, "admin@example.com")
    assert admin is not None
    assert admin.role == "admin"
    login = client.post(
        "/api/auth/login", json={"email": "admin@example.com", "password": ADMIN_PASSWORD}
    )
    assert login.status_code == 200
    assert login.json()["user"]["role"] == "admin"


def test_prompts_for_the_password_twice_when_not_in_the_environment(
    settings: Settings,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("ADMIN_PASSWORD", raising=False)
    answers = iter([ADMIN_PASSWORD, ADMIN_PASSWORD])
    monkeypatch.setattr(getpass, "getpass", lambda prompt="": next(answers))

    assert _run(settings, "--email", "admin@example.com", "--name", "Site Admin") == 0
    assert _user(db_session, "admin@example.com") is not None


def test_mismatched_prompt_answers_create_nothing(
    settings: Settings,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.delenv("ADMIN_PASSWORD", raising=False)
    answers = iter([ADMIN_PASSWORD, "something else entirely"])
    monkeypatch.setattr(getpass, "getpass", lambda prompt="": next(answers))

    assert _run(settings, "--email", "admin@example.com", "--name", "Site Admin") == 1
    assert "do not match" in capsys.readouterr().err
    assert _user(db_session, "admin@example.com") is None


def test_short_password_is_refused(
    settings: Settings,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("ADMIN_PASSWORD", "short")

    assert _run(settings, "--email", "admin@example.com", "--name", "Site Admin") == 1
    assert "at least 8 characters" in capsys.readouterr().err
    assert _user(db_session, "admin@example.com") is None


def test_existing_account_is_not_silently_promoted(
    settings: Settings,
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    register(client, email="raj@example.com")
    monkeypatch.setenv("ADMIN_PASSWORD", ADMIN_PASSWORD)

    assert _run(settings, "--email", "raj@example.com", "--name", "Raj") == 1
    assert "already exists" in capsys.readouterr().err
    existing = _user(db_session, "raj@example.com")
    assert existing is not None
    assert existing.role == "customer"


def test_invalid_email_is_refused(
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("ADMIN_PASSWORD", ADMIN_PASSWORD)

    assert _run(settings, "--email", "not-an-email", "--name", "Site Admin") == 1
    assert "email" in capsys.readouterr().err.lower()
