"""Password hashing (ADR-012, ADR-020)."""

from app.core.passwords import hash_password, simulate_password_check, verify_password


def test_hash_is_argon2id_and_never_the_password() -> None:
    hashed = hash_password("correct horse battery")

    assert hashed.startswith("$argon2id$")
    assert "correct horse battery" not in hashed


def test_same_password_hashes_differently_each_time() -> None:
    # A random salt per hash: identical passwords do not produce identical hashes, so a
    # leaked table does not reveal which users share a password.
    assert hash_password("correct horse battery") != hash_password("correct horse battery")


def test_correct_password_verifies() -> None:
    hashed = hash_password("correct horse battery")

    assert verify_password("correct horse battery", hashed) is True


def test_wrong_password_does_not_verify() -> None:
    hashed = hash_password("correct horse battery")

    assert verify_password("correct horse batterY", hashed) is False


def test_malformed_hash_does_not_verify_or_raise() -> None:
    assert verify_password("anything", "not-a-hash") is False


def test_simulated_check_never_succeeds() -> None:
    # Used for unknown emails at login so they cost about as much time as a real check.
    assert simulate_password_check("anything") is False
