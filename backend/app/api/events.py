"""Event endpoints."""

import uuid

from fastapi import APIRouter, Response, status

from app.api.deps import AdminUser, ClockDep, CurrentUser, EventServiceDep
from app.api.docs import ADMIN_WRITE_ERRORS, AUTH_ERRORS, problem_responses
from app.repositories.events import SortOrder
from app.schemas.common import Page, PageQuery
from app.schemas.events import (
    AddSeatsRequest,
    EventCreate,
    EventResponse,
    EventUpdate,
    SearchFilters,
    SortQuery,
)
from app.services.event_service import (
    EventAlreadyStartedError,
    EventCodeReservedError,
    EventCodeTakenError,
    EventNotFoundError,
    EventStartInPastError,
    InvalidDateRangeError,
    InvalidPriceRangeError,
)

router = APIRouter(prefix="/api/events", tags=["events"])


@router.get("", responses=problem_responses(AUTH_ERRORS))
def list_events(
    user: CurrentUser, service: EventServiceDep, clock: ClockDep, paging: PageQuery
) -> Page[EventResponse]:
    """Upcoming events, soonest first."""
    items, total = service.list_upcoming(offset=paging.offset, limit=paging.page_size)
    now = clock.now()
    return Page(
        items=[EventResponse.of(event, now) for event in items],
        page=paging.page,
        page_size=paging.page_size,
        total=total,
    )


@router.get(
    "/search",
    responses=problem_responses(AUTH_ERRORS, InvalidDateRangeError, InvalidPriceRangeError),
)
def search_events(
    user: CurrentUser,
    service: EventServiceDep,
    clock: ClockDep,
    paging: PageQuery,
    filters: SearchFilters,
    sort: SortQuery = SortOrder.STARTS_AT,
) -> Page[EventResponse]:
    """Upcoming events matching every given filter (name, venue, category, dates, price)."""
    items, total = service.search(filters, sort=sort, offset=paging.offset, limit=paging.page_size)
    now = clock.now()
    return Page(
        items=[EventResponse.of(event, now) for event in items],
        page=paging.page,
        page_size=paging.page_size,
        total=total,
    )


# Routes with a literal path (such as /search) must be declared above this one, or
# "/{event_id}" would capture them and fail to parse "search" as a UUID.
@router.get("/{event_id}", responses=problem_responses(AUTH_ERRORS, EventNotFoundError))
def get_event(
    event_id: uuid.UUID, user: CurrentUser, service: EventServiceDep, clock: ClockDep
) -> EventResponse:
    """One event, including events that have started (shown as not bookable)."""
    return EventResponse.of(service.get(event_id), clock.now())


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    responses=problem_responses(
        ADMIN_WRITE_ERRORS, EventCodeTakenError, EventStartInPastError, EventCodeReservedError
    ),
)
def create_event(
    payload: EventCreate, admin: AdminUser, service: EventServiceDep, clock: ClockDep
) -> EventResponse:
    """Create an event (admin only). All its seats start available."""
    event = service.create(payload.details(), seats=payload.seats_available)
    return EventResponse.of(event, clock.now())


@router.put(
    "/{event_id}",
    responses=problem_responses(
        ADMIN_WRITE_ERRORS,
        EventNotFoundError,
        EventCodeTakenError,
        EventAlreadyStartedError,
        EventStartInPastError,
        EventCodeReservedError,
    ),
)
def update_event(
    event_id: uuid.UUID,
    payload: EventUpdate,
    admin: AdminUser,
    service: EventServiceDep,
    clock: ClockDep,
) -> EventResponse:
    """Replace an upcoming event's details (admin only). Seats are not editable here."""
    event = service.update(event_id, payload.details())
    return EventResponse.of(event, clock.now())


@router.delete(
    "/{event_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=problem_responses(ADMIN_WRITE_ERRORS, EventNotFoundError),
)
def delete_event(event_id: uuid.UUID, admin: AdminUser, service: EventServiceDep) -> Response:
    """Delete an event (admin only). It disappears from listings and cannot be booked;
    existing bookings keep their history.
    """
    service.delete(event_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{event_id}/add-seats",
    responses=problem_responses(ADMIN_WRITE_ERRORS, EventNotFoundError, EventAlreadyStartedError),
)
def add_seats(
    event_id: uuid.UUID,
    payload: AddSeatsRequest,
    admin: AdminUser,
    service: EventServiceDep,
    clock: ClockDep,
) -> EventResponse:
    """Add seats to an upcoming event (admin only)."""
    return EventResponse.of(service.add_seats(event_id, payload.seats), clock.now())
