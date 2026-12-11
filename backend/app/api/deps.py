"""FastAPI dependencies: how request handlers get their collaborators.

Everything comes from ``app.state`` (built once in ``create_app``) or from the request, so
tests can build an app with a different database, clock or secret without patching.
"""

from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.clock import Clock
from app.core.config import Settings
from app.core.errors import ForbiddenError, UnauthorizedError
from app.core.tokens import InvalidTokenError, TokenService
from app.db.session import get_db
from app.models import User
from app.repositories import users
from app.services.auth_service import AuthService
from app.services.booking_service import BookingService
from app.services.event_service import EventService

DbSession = Annotated[Session, Depends(get_db)]


def get_settings_dep(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


SettingsDep = Annotated[Settings, Depends(get_settings_dep)]


def get_token_service(request: Request) -> TokenService:
    service: TokenService = request.app.state.token_service
    return service


TokenServiceDep = Annotated[TokenService, Depends(get_token_service)]


def get_clock(request: Request) -> Clock:
    clock: Clock = request.app.state.clock
    return clock


ClockDep = Annotated[Clock, Depends(get_clock)]


def get_auth_service(session: DbSession, tokens: TokenServiceDep) -> AuthService:
    return AuthService(session, tokens)


AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]


class NotAuthenticatedError(UnauthorizedError):
    code = "NOT_AUTHENTICATED"

    def __init__(self) -> None:
        super().__init__("Sign in to access this resource.")


# auto_error=False: we raise our own errors so every 401 uses the API's error format.
# Using HTTPBearer also gives the OpenAPI docs an "Authorize" button.
_bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)],
    session: DbSession,
    tokens: TokenServiceDep,
) -> User:
    """The user making the request, loaded fresh from the database (ADR-011).

    No header, another scheme or an empty token: NOT_AUTHENTICATED. A token that is
    invalid, expired, or names a user who no longer exists: INVALID_TOKEN.
    """
    if credentials is None:
        raise NotAuthenticatedError()
    user = users.get_by_id(session, tokens.user_id_from(credentials.credentials))
    if user is None:
        raise InvalidTokenError()
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


class AdminRequiredError(ForbiddenError):
    code = "ADMIN_REQUIRED"

    def __init__(self) -> None:
        super().__init__("Only administrators can do this.")


def require_admin(user: CurrentUser) -> User:
    """The current user, who must be an admin: 401 if signed out, 403 if not an admin."""
    if not user.is_admin:
        raise AdminRequiredError()
    return user


AdminUser = Annotated[User, Depends(require_admin)]


def get_event_service(session: DbSession, clock: ClockDep) -> EventService:
    return EventService(session, clock)


EventServiceDep = Annotated[EventService, Depends(get_event_service)]


def get_booking_service(session: DbSession, clock: ClockDep) -> BookingService:
    return BookingService(session, clock)


BookingServiceDep = Annotated[BookingService, Depends(get_booking_service)]
