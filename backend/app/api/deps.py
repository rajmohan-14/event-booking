"""FastAPI dependencies: how request handlers get their collaborators.

Everything comes from ``app.state`` (built once in ``create_app``) or from the request, so
tests can build an app with a different database, clock or secret without patching.
"""

from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.core.tokens import TokenService
from app.db.session import get_db
from app.services.auth_service import AuthService

DbSession = Annotated[Session, Depends(get_db)]


def get_token_service(request: Request) -> TokenService:
    service: TokenService = request.app.state.token_service
    return service


def get_auth_service(
    session: DbSession, tokens: Annotated[TokenService, Depends(get_token_service)]
) -> AuthService:
    return AuthService(session, tokens)


AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]
