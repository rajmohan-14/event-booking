"""Authentication endpoints."""

from fastapi import APIRouter, Response, status

from app.api.cookies import set_session_cookies
from app.api.deps import AuthServiceDep, CurrentUser, SettingsDep
from app.api.docs import AUTH_ERRORS, problem_responses
from app.schemas.auth import AuthResponse, LoginRequest, RegisterRequest, UserResponse
from app.services.auth_service import (
    EmailAlreadyRegisteredError,
    EmailDomainReservedError,
    InvalidCredentialsError,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post(
    "/register",
    status_code=status.HTTP_201_CREATED,
    responses=problem_responses(EmailAlreadyRegisteredError, EmailDomainReservedError),
)
def register(
    payload: RegisterRequest, auth: AuthServiceDep, response: Response, settings: SettingsDep
) -> AuthResponse:
    """Create a customer account and sign it in.

    The access token is returned in the body (for Bearer clients) and set as the HttpOnly
    session cookie, with its CSRF cookie (for the browser app).
    """
    result = auth.register(
        email=payload.email, password=payload.password, full_name=payload.full_name
    )
    set_session_cookies(response, result.token, settings)
    return AuthResponse.of(result)


@router.post("/login", responses=problem_responses(InvalidCredentialsError))
def login(
    payload: LoginRequest, auth: AuthServiceDep, response: Response, settings: SettingsDep
) -> AuthResponse:
    """Exchange email and password for an access token, in the body and as cookies."""
    result = auth.login(email=payload.email, password=payload.password)
    set_session_cookies(response, result.token, settings)
    return AuthResponse.of(result)


@router.get("/me", responses=problem_responses(AUTH_ERRORS, validation=False))
def me(user: CurrentUser) -> UserResponse:
    """The signed-in user's profile."""
    return UserResponse.of(user)
