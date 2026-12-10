"""Access tokens: HS256 JWTs (ADR-011, ADR-020).

Claims: ``sub`` (user id), ``iat`` and ``exp``, all required. The algorithm is a constant
and decoding accepts only that algorithm, so neither ``alg: none`` nor a switched algorithm
in a token's header can change how the token is verified.

Expiry is checked against the injected clock, not the machine clock, so it follows the same
notion of "now" as every other time rule in the system.
"""

import uuid
from dataclasses import dataclass
from datetime import timedelta

import jwt

from app.core.clock import Clock
from app.core.errors import UnauthorizedError

ALGORITHM = "HS256"


class InvalidTokenError(UnauthorizedError):
    code = "INVALID_TOKEN"

    def __init__(self) -> None:
        # One message for every cause: callers learn nothing about why a token failed.
        super().__init__("The access token is invalid or has expired.")


@dataclass(frozen=True)
class IssuedToken:
    access_token: str
    expires_in: int  # seconds


class TokenService:
    def __init__(self, *, secret: str, ttl: timedelta, clock: Clock) -> None:
        self._secret = secret
        self._ttl = ttl
        self._clock = clock

    def issue(self, user_id: uuid.UUID) -> IssuedToken:
        now = self._clock.now()
        claims = {
            "sub": str(user_id),
            "iat": int(now.timestamp()),
            "exp": int((now + self._ttl).timestamp()),
        }
        token = jwt.encode(claims, self._secret, algorithm=ALGORITHM)
        return IssuedToken(access_token=token, expires_in=int(self._ttl.total_seconds()))

    def user_id_from(self, token: str) -> uuid.UUID:
        """Return the user id in a valid token, or raise :class:`InvalidTokenError`."""
        try:
            claims = jwt.decode(
                token,
                self._secret,
                algorithms=[ALGORITHM],
                options={
                    "require": ["exp", "iat", "sub"],
                    # Time checks are done below against the injected clock.
                    "verify_exp": False,
                    "verify_iat": False,
                },
            )
            expires_at = claims["exp"]
            if not isinstance(expires_at, int) or expires_at <= self._clock.now().timestamp():
                raise InvalidTokenError()
            return uuid.UUID(claims["sub"])
        except (jwt.PyJWTError, ValueError, TypeError, AttributeError) as exc:
            raise InvalidTokenError() from exc
