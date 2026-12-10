"""POST /api/auth/register (ADR-020)."""

import uuid

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import User

REGISTER = "/api/auth/register"


def _payload(**overrides: object) -> dict[str, object]:
    return {
        "email": "raj@example.com",
        "password": "correct horse battery",
        "full_name": "Raj Mohan",
        **overrides,
    }


def _users(db_session: Session) -> list[User]:
    return list(db_session.scalars(select(User)))


def test_registration_signs_the_user_in(client: TestClient) -> None:
    response = client.post(REGISTER, json=_payload())

    assert response.status_code == 201
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == 3600
    assert body["access_token"]


def test_registration_returns_a_customer_profile_without_secrets(client: TestClient) -> None:
    user = client.post(REGISTER, json=_payload()).json()["user"]

    assert set(user) == {"id", "email", "full_name", "role", "created_at"}
    assert user["email"] == "raj@example.com"
    assert user["full_name"] == "Raj Mohan"
    assert user["role"] == "customer"


def test_returned_token_belongs_to_the_new_user(client: TestClient, app: FastAPI) -> None:
    body = client.post(REGISTER, json=_payload()).json()

    token_user_id = app.state.token_service.user_id_from(body["access_token"])

    assert token_user_id == uuid.UUID(body["user"]["id"])


def test_password_is_stored_only_as_an_argon2_hash(client: TestClient, db_session: Session) -> None:
    client.post(REGISTER, json=_payload(password="correct horse battery"))

    [user] = _users(db_session)
    assert user.password_hash.startswith("$argon2id$")
    assert "correct horse battery" not in user.password_hash


def test_email_is_trimmed_and_lower_cased(client: TestClient, db_session: Session) -> None:
    response = client.post(REGISTER, json=_payload(email="  Raj@Example.COM "))

    assert response.json()["user"]["email"] == "raj@example.com"
    assert [user.email for user in _users(db_session)] == ["raj@example.com"]


def test_duplicate_email_is_a_conflict_whatever_its_case(
    client: TestClient, db_session: Session
) -> None:
    client.post(REGISTER, json=_payload(email="raj@example.com"))

    response = client.post(REGISTER, json=_payload(email="RAJ@example.com"))

    assert response.status_code == 409
    assert response.json()["code"] == "EMAIL_ALREADY_REGISTERED"
    assert len(_users(db_session)) == 1


def test_password_needs_no_character_mix(client: TestClient) -> None:
    # Decision 1 in ADR-020: length only, no composition rules.
    assert client.post(REGISTER, json=_payload(password="abcdefgh")).status_code == 201


@pytest.mark.parametrize(("password", "status"), [("a" * 7, 422), ("a" * 8, 201)])
def test_password_minimum_is_eight_characters(
    client: TestClient, password: str, status: int
) -> None:
    assert client.post(REGISTER, json=_payload(password=password)).status_code == status


@pytest.mark.parametrize(("password", "status"), [("a" * 128, 201), ("a" * 129, 422)])
def test_password_maximum_is_128_characters(client: TestClient, password: str, status: int) -> None:
    assert client.post(REGISTER, json=_payload(password=password)).status_code == status


def test_role_cannot_be_chosen_at_registration(client: TestClient, db_session: Session) -> None:
    response = client.post(REGISTER, json=_payload(role="admin"))

    assert response.status_code == 422
    assert _users(db_session) == []


@pytest.mark.parametrize(
    "overrides",
    [
        {"email": "not-an-email"},
        {"full_name": "   "},
        {"full_name": "x" * 101},
        {"email": None},
        {"password": 12345678},
    ],
)
def test_invalid_registration_is_rejected(
    client: TestClient, db_session: Session, overrides: dict[str, object]
) -> None:
    response = client.post(REGISTER, json=_payload(**overrides))

    assert response.status_code == 422
    assert response.json()["code"] == "VALIDATION_ERROR"
    assert _users(db_session) == []


def test_full_name_is_trimmed(client: TestClient) -> None:
    user = client.post(REGISTER, json=_payload(full_name="  Raj Mohan  ")).json()["user"]

    assert user["full_name"] == "Raj Mohan"
