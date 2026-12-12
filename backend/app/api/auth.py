"""Authentication endpoints."""

from fastapi import APIRouter, Depends, Response, status

from app.api.cookies import clear_session_cookies, cookie_names, set_session_cookies
from app.api.csrf_protection import CsrfFailedError
from app.api.deps import AuthServiceDep, CurrentUser, SettingsDep
from app.api.docs import AUTH_ERRORS, WRITE_ERRORS, problem_responses
from app.api.sign_in_origin import require_allowed_origin
from app.schemas.auth import (
    AuthResponse,
    CookieNamesResponse,
    LoginRequest,
    RegisterRequest,
    UserResponse,
)
from app.services.auth_service import (
    EmailAlreadyRegisteredError,
    EmailDomainReservedError,
    InvalidCredentialsError,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post(
    "/register",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_allowed_origin)],
    responses=problem_responses(
        CsrfFailedError, EmailAlreadyRegisteredError, EmailDomainReservedError
    ),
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


@router.post(
    "/login",
    dependencies=[Depends(require_allowed_origin)],
    responses=problem_responses(CsrfFailedError, InvalidCredentialsError),
)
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


@router.get("/cookie-names")
def get_cookie_names(settings: SettingsDep) -> CookieNamesResponse:
    """The session cookie names in use: __Host- prefixed with Secure cookies, plain in
    plain-HTTP development. The frontend reads the CSRF cookie by this name.
    """
    names = cookie_names(settings)
    return CookieNamesResponse(access_token=names.access_token, csrf_token=names.csrf_token)


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=problem_responses(WRITE_ERRORS, validation=False),
)
def logout(_user: CurrentUser, response: Response, settings: SettingsDep) -> None:
    """Sign the browser out: expire the session and CSRF cookies.

    With the session cookie this is a cookie-authenticated write, so it needs the CSRF
    token like any other (another site cannot sign a user out). A Bearer token cannot be
    revoked: it stays valid until it expires; this only clears any cookies.
    """
    clear_session_cookies(response, settings)
