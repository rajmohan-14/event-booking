"""Access tokens (ADR-011, ADR-020): HS256 JWTs valid for 60 minutes."""

import base64
import json
import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest

from app.core.clock import FixedClock
from app.core.tokens import InvalidTokenError, TokenService

SECRET = "test-secret-that-is-at-least-32-characters-long"
NOW = datetime.now(UTC).replace(microsecond=0)


def _service(now: datetime = NOW, secret: str = SECRET) -> TokenService:
    return TokenService(secret=secret, ttl=timedelta(minutes=60), clock=FixedClock(now))


def _b64(data: dict[str, object]) -> str:
    return base64.urlsafe_b64encode(json.dumps(data).encode()).rstrip(b"=").decode()


def test_issued_token_identifies_the_user() -> None:
    user_id = uuid.uuid4()
    service = _service()

    token = service.issue(user_id)

    assert service.user_id_from(token.access_token) == user_id


def test_token_lasts_sixty_minutes() -> None:
    token = _service().issue(uuid.uuid4())

    claims = jwt.decode(token.access_token, SECRET, algorithms=["HS256"])
    assert token.expires_in == 3600
    assert claims["iat"] == int(NOW.timestamp())
    assert claims["exp"] == int((NOW + timedelta(minutes=60)).timestamp())


def test_expired_token_is_rejected() -> None:
    issued_long_ago = _service(now=NOW - timedelta(minutes=61)).issue(uuid.uuid4())

    with pytest.raises(InvalidTokenError):
        _service().user_id_from(issued_long_ago.access_token)


def test_token_signed_with_another_secret_is_rejected() -> None:
    forged = _service(secret="a-different-secret-also-32-characters-long!").issue(uuid.uuid4())

    with pytest.raises(InvalidTokenError):
        _service().user_id_from(forged.access_token)


def test_tampered_payload_is_rejected() -> None:
    header, _, signature = _service().issue(uuid.uuid4()).access_token.split(".")
    other_user = _b64(
        {"sub": str(uuid.uuid4()), "iat": int(NOW.timestamp()), "exp": int(NOW.timestamp()) + 60}
    )

    with pytest.raises(InvalidTokenError):
        _service().user_id_from(f"{header}.{other_user}.{signature}")


def test_unsigned_alg_none_token_is_rejected() -> None:
    claims = {"sub": str(uuid.uuid4()), "iat": int(NOW.timestamp()), "exp": 9999999999}
    unsigned = f"{_b64({'alg': 'none', 'typ': 'JWT'})}.{_b64(claims)}."

    with pytest.raises(InvalidTokenError):
        _service().user_id_from(unsigned)


# PyJWT warns that our key is short *for HS512*; forging such a token is the point here.
@pytest.mark.filterwarnings("ignore::jwt.warnings.InsecureKeyLengthWarning")
def test_token_using_a_different_algorithm_is_rejected() -> None:
    # Even with the right secret: only HS256 is accepted, so the algorithm in the token's
    # header can never choose how it is verified.
    claims = {"sub": str(uuid.uuid4()), "iat": int(NOW.timestamp()), "exp": 9999999999}
    hs512 = jwt.encode(claims, SECRET, algorithm="HS512")

    with pytest.raises(InvalidTokenError):
        _service().user_id_from(hs512)


@pytest.mark.parametrize(
    "claims",
    [
        {"iat": 1, "exp": 9999999999},  # no subject
        {"sub": "not-a-uuid", "iat": 1, "exp": 9999999999},
        {"sub": "6f1c2e8a-9b0d-4c3e-8f7a-6b5c4d3e2f1a", "iat": 1},  # never expires
    ],
)
def test_token_with_missing_or_invalid_claims_is_rejected(claims: dict[str, object]) -> None:
    token = jwt.encode(claims, SECRET, algorithm="HS256")

    with pytest.raises(InvalidTokenError):
        _service().user_id_from(token)


@pytest.mark.parametrize("garbage", ["", "abc", "a.b.c", "Bearer x.y.z"])
def test_garbage_is_rejected(garbage: str) -> None:
    with pytest.raises(InvalidTokenError):
        _service().user_id_from(garbage)


def test_rejection_is_a_401_with_a_stable_code() -> None:
    with pytest.raises(InvalidTokenError) as caught:
        _service().user_id_from("abc")

    assert caught.value.status_code == 401
    assert caught.value.code == "INVALID_TOKEN"
