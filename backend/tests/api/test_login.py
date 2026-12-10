"""POST /api/auth/login (ADR-012, ADR-020)."""

import uuid

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.services import auth_service

LOGIN = "/api/auth/login"
EMAIL = "raj@example.com"
PASSWORD = "correct horse battery"


@pytest.fixture
def registered_id(client: TestClient) -> uuid.UUID:
    response = client.post(
        "/api/auth/register",
        json={"email": EMAIL, "password": PASSWORD, "full_name": "Raj Mohan"},
    )
    assert response.status_code == 201
    return uuid.UUID(response.json()["user"]["id"])


def _without_request_id(body: dict[str, object]) -> dict[str, object]:
    return {key: value for key, value in body.items() if key != "request_id"}


def test_valid_credentials_return_a_token_for_that_user(
    client: TestClient, app: FastAPI, registered_id: uuid.UUID
) -> None:
    response = client.post(LOGIN, json={"email": EMAIL, "password": PASSWORD})

    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == 3600
    assert body["user"]["id"] == str(registered_id)
    assert app.state.token_service.user_id_from(body["access_token"]) == registered_id


def test_email_is_matched_case_insensitively(client: TestClient, registered_id: uuid.UUID) -> None:
    response = client.post(LOGIN, json={"email": "  RAJ@Example.com ", "password": PASSWORD})

    assert response.status_code == 200


def test_wrong_password_is_rejected(client: TestClient, registered_id: uuid.UUID) -> None:
    response = client.post(LOGIN, json={"email": EMAIL, "password": "wrong horse battery"})

    assert response.status_code == 401
    assert response.json()["code"] == "INVALID_CREDENTIALS"
    assert response.headers["www-authenticate"] == "Bearer"


def test_unknown_email_and_wrong_password_are_indistinguishable(
    client: TestClient, registered_id: uuid.UUID
) -> None:
    wrong_password = client.post(LOGIN, json={"email": EMAIL, "password": "wrong password!"})
    unknown_email = client.post(
        LOGIN, json={"email": "nobody@example.com", "password": "wrong password!"}
    )

    assert unknown_email.status_code == wrong_password.status_code == 401
    assert _without_request_id(unknown_email.json()) == _without_request_id(wrong_password.json())


def test_unknown_email_still_costs_a_password_check(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Without this, "no such user" answers much faster than "wrong password", and response
    # times would reveal which emails are registered.
    calls: list[str] = []
    monkeypatch.setattr(
        auth_service, "simulate_password_check", lambda password: calls.append(password) or False
    )

    client.post(LOGIN, json={"email": "nobody@example.com", "password": "some password"})

    assert calls == ["some password"]


def test_password_must_match_exactly_including_spaces(client: TestClient) -> None:
    client.post(
        "/api/auth/register",
        json={"email": EMAIL, "password": "  spaced password  ", "full_name": "Raj"},
    )

    trimmed = client.post(LOGIN, json={"email": EMAIL, "password": "spaced password"})
    exact = client.post(LOGIN, json={"email": EMAIL, "password": "  spaced password  "})

    assert trimmed.status_code == 401
    assert exact.status_code == 200


@pytest.mark.parametrize(
    "body",
    [
        {"email": EMAIL},
        {"password": PASSWORD},
        {"email": EMAIL, "password": ""},
        {"email": EMAIL, "password": PASSWORD, "remember_me": True},
    ],
)
def test_malformed_login_is_a_validation_error(client: TestClient, body: dict[str, object]) -> None:
    response = client.post(LOGIN, json=body)

    assert response.status_code == 422
    assert response.json()["code"] == "VALIDATION_ERROR"
