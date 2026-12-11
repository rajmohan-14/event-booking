"""Administrative commands.

    python -m app.cli create-admin --email admin@example.com --name "Site Admin"
    python -m app.cli seed-demo [--allow-production]

The password is read from the ADMIN_PASSWORD environment variable, or asked for twice at a
prompt. It is never a command-line argument, because arguments end up in shell history and
in process listings.
"""

import argparse
import getpass
import os
import sys
from collections.abc import Sequence

from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy.orm import Session

from app.core.clock import SystemClock
from app.core.config import Settings, get_settings
from app.core.passwords import MAX_PASSWORD_LENGTH, MIN_PASSWORD_LENGTH
from app.db.session import build_engine
from app.models import Role
from app.services.auth_service import (
    EmailAlreadyRegisteredError,
    EmailDomainReservedError,
    create_user,
)
from app.services.demo_service import (
    DEMO_ADMIN,
    DEMO_EVALUATOR,
    DemoResetBlockedError,
    reset_demo,
)


class CommandError(Exception):
    """A problem with the command's input, reported to the user without a traceback."""


def main(argv: Sequence[str] | None = None, settings: Settings | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    create_admin = commands.add_parser("create-admin", help="create an administrator account")
    create_admin.add_argument("--email", required=True)
    create_admin.add_argument("--name", required=True, help="the admin's full name")
    seed_demo = commands.add_parser(
        "seed-demo", help="replace the demo accounts, events and bookings (demo data only)"
    )
    seed_demo.add_argument(
        "--allow-production",
        action="store_true",
        help="seed even when ENVIRONMENT=production (for a deliberately public demo)",
    )
    args = parser.parse_args(argv)
    settings = settings or get_settings()

    try:
        if args.command == "seed-demo":
            _seed_demo(settings, allow_production=args.allow_production)
            return 0
        email = _valid_email(args.email)
        name = _valid_name(args.name)
        password = _password_from_environment_or_prompt()
        _create_admin(settings, email=email, name=name, password=password)
    except CommandError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    print(f"Created administrator {email}")
    return 0


def _seed_demo(settings: Settings, *, allow_production: bool) -> None:
    if settings.environment == "production" and not allow_production:
        raise CommandError(
            "refusing to seed demo data in production; pass --allow-production if this "
            "deployment is meant to be a public demo"
        )
    engine = build_engine(settings)
    try:
        with Session(engine) as session:
            report = reset_demo(session, SystemClock())
    except DemoResetBlockedError as exc:
        raise CommandError(str(exc)) from exc
    finally:
        engine.dispose()
    print(
        f"Demo reset: {report.users} users, {report.events} events, {report.bookings} bookings.\n"
        f"  Evaluator: {DEMO_EVALUATOR.email} / {DEMO_EVALUATOR.password}\n"
        f"  Admin:     {DEMO_ADMIN.email} / {DEMO_ADMIN.password}"
    )


def _valid_email(raw: str) -> str:
    try:
        return TypeAdapter(EmailStr).validate_python(raw.strip()).lower()
    except ValidationError as exc:
        raise CommandError(f"'{raw}' is not a valid email address") from exc


def _valid_name(raw: str) -> str:
    name = raw.strip()
    if not 1 <= len(name) <= 100:
        raise CommandError("the name must be between 1 and 100 characters")
    return name


def _password_from_environment_or_prompt() -> str:
    password = os.environ.get("ADMIN_PASSWORD")
    if password is None:
        password = getpass.getpass("Password: ")
        if getpass.getpass("Repeat password: ") != password:
            raise CommandError("the passwords do not match")
    if len(password) < MIN_PASSWORD_LENGTH:
        raise CommandError(f"the password must be at least {MIN_PASSWORD_LENGTH} characters")
    if len(password) > MAX_PASSWORD_LENGTH:
        raise CommandError(f"the password must be at most {MAX_PASSWORD_LENGTH} characters")
    return password


def _create_admin(settings: Settings, *, email: str, name: str, password: str) -> None:
    engine = build_engine(settings)
    try:
        with Session(engine) as session:
            create_user(session, email=email, password=password, full_name=name, role=Role.ADMIN)
    except EmailDomainReservedError as exc:
        raise CommandError(f"the domain of {email} is reserved for demo accounts") from exc
    except EmailAlreadyRegisteredError as exc:
        # Promoting an existing account is a different, deliberate action; never do it here.
        raise CommandError(f"an account with {email} already exists") from exc
    finally:
        engine.dispose()


if __name__ == "__main__":
    sys.exit(main())
