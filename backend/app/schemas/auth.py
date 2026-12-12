"""Request and response bodies for /api/auth (docs/api-contract.md)."""

import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints, field_validator

from app.core.passwords import MAX_PASSWORD_LENGTH, MIN_PASSWORD_LENGTH
from app.models import User
from app.services.auth_service import AuthResult

# Passwords are never trimmed: surrounding spaces are part of what the user chose.
Password = Annotated[
    str, Field(min_length=MIN_PASSWORD_LENGTH, max_length=MAX_PASSWORD_LENGTH, strict=True)
]
FullName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class RegisterRequest(BaseModel):
    # extra="forbid": unknown fields, e.g. {"role": "admin"}, are rejected rather than ignored.
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    password: Password
    full_name: FullName

    @field_validator("email", mode="before")
    @classmethod
    def _trim_email(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value

    @field_validator("email")
    @classmethod
    def _lower_case_email(cls, value: str) -> str:
        return value.lower()


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # A plain string, not EmailStr: a malformed email simply matches no account (401),
    # rather than giving a different answer from an unknown one.
    email: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=254)]
    # No minimum-length policy here (that is for choosing a password); the cap stops huge
    # inputs being hashed.
    password: Annotated[str, Field(min_length=1, max_length=MAX_PASSWORD_LENGTH, strict=True)]


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    full_name: str
    role: str
    created_at: datetime

    @classmethod
    def of(cls, user: User) -> "UserResponse":
        return cls.model_validate(user)


class CookieNamesResponse(BaseModel):
    """The session cookie names this server uses (they depend on COOKIE_SECURE)."""

    access_token: str
    csrf_token: str


class AuthResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int
    user: UserResponse

    @classmethod
    def of(cls, result: AuthResult) -> "AuthResponse":
        return cls(
            access_token=result.token.access_token,
            expires_in=result.token.expires_in,
            user=UserResponse.of(result.user),
        )
