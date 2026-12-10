"""Two people registering the same email at the same moment (ADR-020).

Both requests can pass the "is this email taken?" check before either inserts. The
database's UNIQUE constraint must decide, and the loser must get the normal 409 error,
not a 500.
"""

import threading
from datetime import timedelta

from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from app.core.clock import SystemClock
from app.core.tokens import TokenService
from app.models import User
from app.services.auth_service import AuthService, EmailAlreadyRegisteredError

ATTEMPTS = 10


def test_simultaneous_registrations_create_exactly_one_account(clean_db: Engine) -> None:
    tokens = TokenService(
        secret="test-secret-that-is-at-least-32-characters-long",
        ttl=timedelta(minutes=60),
        clock=SystemClock(),
    )
    start = threading.Barrier(ATTEMPTS)
    outcomes: list[str] = []
    lock = threading.Lock()

    def register() -> None:
        with Session(clean_db) as session:
            service = AuthService(session, tokens)
            start.wait()  # release every thread at once
            try:
                service.register(
                    email="raj@example.com", password="correct horse battery", full_name="Raj"
                )
                outcome = "created"
            except EmailAlreadyRegisteredError:
                outcome = "conflict"
            except Exception as exc:  # anything else is a bug; record it for the assertion
                outcome = f"unexpected {type(exc).__name__}"
        with lock:
            outcomes.append(outcome)

    threads = [threading.Thread(target=register) for _ in range(ATTEMPTS)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert sorted(outcomes) == ["conflict"] * (ATTEMPTS - 1) + ["created"]
    with Session(clean_db) as session:
        assert session.scalar(select(func.count()).select_from(User)) == 1
