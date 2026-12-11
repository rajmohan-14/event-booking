"""The evaluator demo: a realistic, repeatable data set (ADR-024).

reset_demo() replaces every demo-owned record - users at the demo email domain, events with
the DEMO- code prefix, and bookings made by demo users - and nothing else, in a single
transaction. The API refuses to create records in that namespace (app/core/demo.py), so
"demo-owned" can only mean "created by this module".

Dates are relative to the clock, so a reset at any time gives the same shape of demo:
events this week, a show starting within the hour, a sold-out night, past events.
"""

import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy import delete, func, select, text, update
from sqlalchemy.orm import Session

from app.core.clock import Clock
from app.core.demo import DEMO_EMAIL_DOMAIN, DEMO_EVENT_CODE_PREFIX
from app.core.passwords import hash_password
from app.models import Booking, BookingStatus, Event, Role, User

_DEMO_USER = User.email.like(f"%@{DEMO_EMAIL_DOMAIN}")
_DEMO_EVENT = Event.code.like(f"{DEMO_EVENT_CODE_PREFIX}%")


@dataclass(frozen=True)
class DemoAccount:
    email: str
    password: str
    full_name: str
    role: Role


# Published on purpose: the landing page's demo buttons and the README use them.
DEMO_EVALUATOR = DemoAccount(
    "evaluator@lumen.demo", "lumen-evaluator", "Evaluator (demo)", Role.CUSTOMER
)
DEMO_ADMIN = DemoAccount("admin@lumen.demo", "lumen-admin-demo", "Admin (demo)", Role.ADMIN)
# Background customers whose bookings make the sales figures realistic. They get a random,
# never-revealed password, so nobody can sign in as them.
_GUESTS = [
    ("guest.aarav@lumen.demo", "Aarav (demo)"),
    ("guest.meera@lumen.demo", "Meera (demo)"),
    ("guest.kabir@lumen.demo", "Kabir (demo)"),
    ("guest.ananya@lumen.demo", "Ananya (demo)"),
]


@dataclass(frozen=True)
class _DemoEvent:
    key: str
    name: str
    venue: str
    category: str
    starts_in: timedelta  # negative for past events
    price: str
    seats: int
    description: str

    @property
    def code(self) -> str:
        return f"{DEMO_EVENT_CODE_PREFIX}{self.key}"


_D = timedelta(days=1)
_EVENTS = [
    _DemoEvent(
        "SUNSET-SITAR",
        "Sunset Sitar Session",
        "Lakeside Amphitheatre, Pune",
        "concert",
        timedelta(minutes=40),
        "650.00",
        60,
        "An open-air raga set as the sun goes down over the lake.",
    ),
    _DemoEvent(
        "MIDNIGHT-SONATA",
        "Midnight Sonata",
        "The Foundry, Mumbai",
        "concert",
        2 * _D,
        "1800.00",
        120,
        "Late-night piano works by candlelight in a converted mill.",
    ),
    _DemoEvent(
        "LAST-LAUGH",
        "The Last Laugh",
        "Canvas Club, Mumbai",
        "comedy",
        3 * _D,
        "499.00",
        30,
        "Five comics, one mic, no safety net. Sold out.",
    ),
    _DemoEvent(
        "JAZZ-TERRACE",
        "Jazz on the Terrace",
        "Rooftop Nine, Bengaluru",
        "concert",
        4 * _D,
        "1200.00",
        40,
        "A quartet under the stars. Only a couple of seats remain.",
    ),
    _DemoEvent(
        "OPEN-SOURCE-SAT",
        "Open Source Saturday",
        "Commons Hall, Bengaluru",
        "workshop",
        5 * _D,
        "0.00",
        80,
        "Bring a laptop: pair with maintainers on your first contribution. Free.",
    ),
    _DemoEvent(
        "COASTLINE-CUP",
        "Coastline Cup Final",
        "Marine Drive Arena, Mumbai",
        "sports",
        6 * _D,
        "850.00",
        800,
        "The season decider between two harbour-city rivals.",
    ),
    _DemoEvent(
        "HAMLET-REIMAGINED",
        "Hamlet, Reimagined",
        "Blackbox Theatre, Delhi",
        "theatre",
        8 * _D,
        "900.00",
        150,
        "Shakespeare's tragedy staged in the round, in ninety minutes.",
    ),
    _DemoEvent(
        "IMPROV-AFTER-DARK",
        "Improv After Dark",
        "Third Act Lounge, Bengaluru",
        "comedy",
        9 * _D,
        "399.00",
        80,
        "Scenes built from audience suggestions. No two nights alike.",
    ),
    _DemoEvent(
        "DEVCONF",
        "DevConf India 2027",
        "Harbour Convention Centre, Kochi",
        "conference",
        12 * _D,
        "2499.00",
        400,
        "Two tracks on distributed systems, developer tooling and platform teams.",
    ),
    _DemoEvent(
        "CERAMICS-STUDIO",
        "Wheel and Kiln: Ceramics for Beginners",
        "Mud House Studio, Goa",
        "workshop",
        14 * _D,
        "2200.00",
        12,
        "Throw, trim and glaze your first bowl. Small group, all materials included.",
    ),
    _DemoEvent(
        "DESIGN-SYSTEMS",
        "Design Systems Summit",
        "The Atrium, Hyderabad",
        "conference",
        18 * _D,
        "1999.00",
        250,
        "Tokens, governance and the craft of shared component libraries.",
    ),
    _DemoEvent(
        "CITY-HALF-MARATHON",
        "Deccan City Half Marathon",
        "Fergusson Grounds, Pune",
        "sports",
        20 * _D,
        "1500.00",
        1000,
        "21.1 km through the old city at dawn. Timing chip included.",
    ),
    _DemoEvent(
        "MONSOON-STORIES",
        "Monsoon Stories",
        "Courtyard Stage, Jaipur",
        "theatre",
        25 * _D,
        "600.00",
        120,
        "Folk tales of the rains, told with live music and shadow puppetry.",
    ),
    _DemoEvent(
        "SYNTH-LAB",
        "Modular Synth Lab",
        "Signal Room, Mumbai",
        "workshop",
        30 * _D,
        "1600.00",
        20,
        "Patch oscillators, filters and sequencers on real hardware.",
    ),
    _DemoEvent(
        "ORCHESTRA-GALA",
        "Spring Orchestra Gala",
        "Riverside Concert Hall, Kolkata",
        "concert",
        35 * _D,
        "3500.00",
        600,
        "A full symphony orchestra and choir in a programme of romantic classics.",
    ),
    _DemoEvent(
        "WINTER-JAZZ",
        "Winter Jazz Sessions",
        "The Foundry, Mumbai",
        "concert",
        -6 * _D,
        "1000.00",
        100,
        "A week of late sets from the city's best trios.",
    ),
    _DemoEvent(
        "KABADDI-FINAL",
        "Inter-City Kabaddi Final",
        "Shivaji Park Arena, Mumbai",
        "sports",
        -3 * _D,
        "300.00",
        2000,
        "Raid, tackle, repeat: the final of the inter-city league.",
    ),
    _DemoEvent(
        "STANDUP-SPECIAL",
        "Standup Saturday Special",
        "Canvas Club, Mumbai",
        "comedy",
        -10 * _D,
        "450.00",
        60,
        "A showcase of new voices from the open-mic circuit.",
    ),
]


@dataclass(frozen=True)
class _DemoBooking:
    email: str
    event_key: str
    tickets: int
    booked_ago: timedelta
    cancelled_ago: timedelta | None = None


_EVALUATOR = DEMO_EVALUATOR.email
_BOOKINGS = [
    # The evaluator: two upcoming, two past, two cancelled.
    _DemoBooking(_EVALUATOR, "MIDNIGHT-SONATA", 2, booked_ago=2 * _D),
    _DemoBooking(_EVALUATOR, "COASTLINE-CUP", 4, booked_ago=timedelta(hours=5)),
    _DemoBooking(_EVALUATOR, "WINTER-JAZZ", 2, booked_ago=9 * _D),
    _DemoBooking(_EVALUATOR, "KABADDI-FINAL", 3, booked_ago=5 * _D),
    _DemoBooking(_EVALUATOR, "HAMLET-REIMAGINED", 2, booked_ago=3 * _D, cancelled_ago=2 * _D),
    _DemoBooking(_EVALUATOR, "STANDUP-SPECIAL", 1, booked_ago=15 * _D, cancelled_ago=12 * _D),
    # Guests: The Last Laugh sold out (30 of 30), two seats left at the terrace (38 of 40).
    _DemoBooking("guest.aarav@lumen.demo", "LAST-LAUGH", 10, booked_ago=6 * _D),
    _DemoBooking("guest.meera@lumen.demo", "LAST-LAUGH", 10, booked_ago=5 * _D),
    _DemoBooking("guest.kabir@lumen.demo", "LAST-LAUGH", 6, booked_ago=4 * _D),
    _DemoBooking("guest.ananya@lumen.demo", "LAST-LAUGH", 4, booked_ago=2 * _D),
    _DemoBooking("guest.aarav@lumen.demo", "JAZZ-TERRACE", 20, booked_ago=7 * _D),
    _DemoBooking("guest.meera@lumen.demo", "JAZZ-TERRACE", 10, booked_ago=3 * _D),
    _DemoBooking("guest.kabir@lumen.demo", "JAZZ-TERRACE", 8, booked_ago=1 * _D),
    _DemoBooking("guest.ananya@lumen.demo", "DEVCONF", 6, booked_ago=4 * _D),
    _DemoBooking("guest.kabir@lumen.demo", "DEVCONF", 2, booked_ago=3 * _D, cancelled_ago=1 * _D),
    _DemoBooking("guest.meera@lumen.demo", "SUNSET-SITAR", 4, booked_ago=2 * _D),
    _DemoBooking("guest.aarav@lumen.demo", "WINTER-JAZZ", 6, booked_ago=12 * _D),
    _DemoBooking("guest.ananya@lumen.demo", "KABADDI-FINAL", 12, booked_ago=8 * _D),
    _DemoBooking("guest.meera@lumen.demo", "CERAMICS-STUDIO", 3, booked_ago=6 * _D),
    _DemoBooking("guest.kabir@lumen.demo", "OPEN-SOURCE-SAT", 2, booked_ago=1 * _D),
]


@dataclass(frozen=True)
class DemoReport:
    users: int
    events: int
    bookings: int


class DemoResetBlockedError(Exception):
    """A real customer's booking refers to a demo event, so the reset cannot proceed.

    Names the events by code and name only; nothing about the customers.
    """

    def __init__(self, events: list[tuple[str, str]]) -> None:
        listed = ", ".join(f"{code} ({name})" for code, name in events)
        super().__init__(
            "Demo reset aborted and nothing was changed: bookings by real customers refer "
            f"to these demo events: {listed}. Those bookings must not be deleted, so the "
            "demo cannot be reset while they exist."
        )


def reset_demo(session: Session, clock: Clock) -> DemoReport:
    """Replace all demo-owned data in one transaction; any failure rolls back everything."""
    try:
        # Lock the demo events first: no new booking on them can slip in mid-reset.
        session.execute(select(Event.id).where(_DEMO_EVENT).order_by(Event.id).with_for_update())
        _refuse_if_real_customers_booked_demo_events(session)
        _remove_demo_owned_data(session)
        report = _create_demo_data(session, clock.now())
        session.flush()
        _verify_seat_balance(session)
        session.commit()
        return report
    except BaseException:
        session.rollback()
        raise


def _refuse_if_real_customers_booked_demo_events(session: Session) -> None:
    blocked = session.execute(
        select(Event.code, Event.name)
        .join(Booking, Booking.event_id == Event.id)
        .join(User, User.id == Booking.user_id)
        .where(_DEMO_EVENT, ~_DEMO_USER)
        .distinct()
        .order_by(Event.code)
    ).all()
    if blocked:
        raise DemoResetBlockedError([(code, name) for code, name in blocked])


def _remove_demo_owned_data(session: Session) -> None:
    demo_user_ids = select(User.id).where(_DEMO_USER)

    # A demo user's confirmed booking on a *real* event is demo-owned and is removed, but
    # its seats belong to the real event and go back to it, keeping that event balanced.
    returned = session.execute(
        select(Booking.event_id, func.sum(Booking.tickets))
        .join(Event, Event.id == Booking.event_id)
        .where(
            Booking.user_id.in_(demo_user_ids),
            Booking.status == BookingStatus.CONFIRMED.value,
            ~_DEMO_EVENT,
        )
        .group_by(Booking.event_id)
    ).all()
    for event_id, tickets in returned:
        session.execute(
            update(Event)
            .where(Event.id == event_id)
            .values(seats_available=Event.seats_available + tickets)
        )

    # Only demo-owned rows, identified by the demo namespace. After the refusal check, every
    # booking on a demo event belongs to a demo user.
    session.execute(delete(Booking).where(Booking.user_id.in_(demo_user_ids)))
    session.execute(delete(Event).where(_DEMO_EVENT))
    session.execute(delete(User).where(_DEMO_USER))


def _create_demo_data(session: Session, now: datetime) -> DemoReport:
    guest_hash = hash_password(secrets.token_urlsafe(32))
    users = {
        account.email: User(
            id=uuid.uuid4(),
            email=account.email,
            full_name=account.full_name,
            password_hash=hash_password(account.password),
            role=account.role.value,
        )
        for account in (DEMO_EVALUATOR, DEMO_ADMIN)
    }
    for email, name in _GUESTS:
        users[email] = User(
            id=uuid.uuid4(),
            email=email,
            full_name=name,
            password_hash=guest_hash,
            role=Role.CUSTOMER.value,
        )

    events = {
        spec.key: Event(
            code=spec.code,
            name=spec.name,
            venue=spec.venue,
            category=spec.category,
            description=spec.description,
            starts_at=_start_time(now, spec.starts_in),
            ticket_price=Decimal(spec.price),
            total_seats=spec.seats,
            seats_available=spec.seats,
        )
        for spec in _EVENTS
    }

    bookings = []
    for spec in _BOOKINGS:
        event = events[spec.event_key]
        booked_at = now - spec.booked_ago
        cancelled_at = now - spec.cancelled_ago if spec.cancelled_ago is not None else None
        _check_timeline(spec, event.starts_at, booked_at, cancelled_at, now)
        if cancelled_at is None:
            event.seats_available -= spec.tickets
        bookings.append(
            Booking(
                user_id=users[spec.email].id,
                event=event,
                tickets=spec.tickets,
                unit_price=event.ticket_price,
                total_price=event.ticket_price * spec.tickets,
                status=(
                    BookingStatus.CANCELLED.value
                    if cancelled_at is not None
                    else BookingStatus.CONFIRMED.value
                ),
                created_at=booked_at,
                cancelled_at=cancelled_at,
            )
        )

    session.add_all([*users.values(), *events.values(), *bookings])
    return DemoReport(users=len(users), events=len(events), bookings=len(bookings))


def _start_time(now: datetime, starts_in: timedelta) -> datetime:
    """Whole-day offsets land at 14:00 UTC (19:30 in India); shorter ones stay exact."""
    if abs(starts_in) < _D:
        return (now + starts_in).replace(second=0, microsecond=0)
    return (now + starts_in).replace(hour=14, minute=0, second=0, microsecond=0)


def _check_timeline(
    spec: _DemoBooking,
    starts_at: datetime,
    booked_at: datetime,
    cancelled_at: datetime | None,
    now: datetime,
) -> None:
    """The demo must obey the same rules as real data: book and cancel before the start."""
    if not booked_at < starts_at:
        raise ValueError(f"demo booking for {spec.event_key} is made after the event starts")
    if cancelled_at is not None and not booked_at < cancelled_at < min(starts_at, now):
        raise ValueError(f"demo cancellation for {spec.event_key} is out of order")


def _verify_seat_balance(session: Session) -> None:
    """Every event: total seats = seats available + tickets in confirmed bookings."""
    unbalanced = (
        session.execute(
            text(
                "SELECT e.code FROM events e LEFT JOIN bookings b "
                "ON b.event_id = e.id AND b.status = 'confirmed' "
                "GROUP BY e.id "
                "HAVING e.total_seats <> e.seats_available + COALESCE(SUM(b.tickets), 0)"
            )
        )
        .scalars()
        .all()
    )
    if unbalanced:
        raise RuntimeError(f"seat balance broken after demo reset: {', '.join(unbalanced)}")
