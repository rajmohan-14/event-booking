"""Account registration and sign-in (ADR-020)."""

from dataclasses import dataclass

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.demo import DEMO_EMAIL_DOMAIN, is_demo_email
from app.core.errors import ConflictError, UnauthorizedError, UnprocessableError
from app.core.passwords import hash_password, simulate_password_check, verify_password
from app.core.tokens import IssuedToken, TokenService
from app.db.errors import violated_constraint
from app.models import Role, User
from app.repositories import users

UNIQUE_EMAIL_CONSTRAINT = "uq_users_email"


class EmailAlreadyRegisteredError(ConflictError):
    code = "EMAIL_ALREADY_REGISTERED"

    def __init__(self) -> None:
        super().__init__("An account with this email already exists.")


class EmailDomainReservedError(UnprocessableError):
    code = "EMAIL_DOMAIN_RESERVED"

    def __init__(self) -> None:
        super().__init__(f"Addresses at {DEMO_EMAIL_DOMAIN} are reserved for demo accounts.")


class InvalidCredentialsError(UnauthorizedError):
    code = "INVALID_CREDENTIALS"

    def __init__(self) -> None:
        # Deliberately the same for an unknown email and a wrong password.
        super().__init__("Incorrect email or password.")


@dataclass(frozen=True)
class AuthResult:
    user: User
    token: IssuedToken


def normalise_email(email: str) -> str:
    return email.strip().lower()


class AuthService:
    def __init__(self, session: Session, tokens: TokenService) -> None:
        self._session = session
        self._tokens = tokens

    def register(self, *, email: str, password: str, full_name: str) -> AuthResult:
        """Create a customer account and sign it in."""
        user = create_user(
            self._session, email=email, password=password, full_name=full_name, role=Role.CUSTOMER
        )
        return AuthResult(user=user, token=self._tokens.issue(user.id))

    def login(self, *, email: str, password: str) -> AuthResult:
        """Sign in with email and password.

        Raises :class:`InvalidCredentialsError` for an unknown email or a wrong password,
        with the same message and roughly the same response time in both cases.
        """
        user = users.get_by_email(self._session, normalise_email(email))
        if user is None:
            simulate_password_check(password)
            raise InvalidCredentialsError()
        if not verify_password(password, user.password_hash):
            raise InvalidCredentialsError()
        return AuthResult(user=user, token=self._tokens.issue(user.id))


def create_user(session: Session, *, email: str, password: str, full_name: str, role: Role) -> User:
    """Create and commit an account. Used by registration and by the create-admin command.

    Raises :class:`EmailDomainReservedError` for the demo domain (only the demo seed creates
    those accounts), and :class:`EmailAlreadyRegisteredError` if the email is taken,
    including when a simultaneous registration wins the race between check and insert.
    """
    email = normalise_email(email)
    if is_demo_email(email):
        raise EmailDomainReservedError()
    if users.get_by_email(session, email) is not None:
        raise EmailAlreadyRegisteredError()

    user = User(
        email=email, full_name=full_name, password_hash=hash_password(password), role=role.value
    )
    session.add(user)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        if violated_constraint(exc) == UNIQUE_EMAIL_CONSTRAINT:
            raise EmailAlreadyRegisteredError() from exc
        raise
    return user
