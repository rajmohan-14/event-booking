"""Password hashing with Argon2id (ADR-012).

Argon2id is memory-hard: each guess costs an attacker memory as well as CPU, which makes
GPU cracking of a leaked hash table expensive. Parameters are pwdlib's defaults.
"""

from pwdlib import PasswordHash
from pwdlib.exceptions import UnknownHashError
from pwdlib.hashers.argon2 import Argon2Hasher

# ADR-020: length is the only rule. The maximum stops huge inputs being hashed.
MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_LENGTH = 128

_password_hash = PasswordHash((Argon2Hasher(),))

# A real hash of a random value, so checking against it costs the same as a real check.
_DUMMY_HASH = _password_hash.hash("dummy password used only for timing equalisation")


def hash_password(password: str) -> str:
    return _password_hash.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _password_hash.verify(password, password_hash)
    except UnknownHashError:
        return False


def simulate_password_check(password: str) -> bool:
    """Spend the time of a real verification and fail.

    Called at login when the email is unknown. Without it, "no such user" would answer
    noticeably faster than "wrong password", and response times would reveal which
    emails are registered.
    """
    _password_hash.verify(password, _DUMMY_HASH)
    return False
