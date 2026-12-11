"""Booking endpoints."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Header, Query, Response, status

from app.api.deps import BookingServiceDep, ClockDep, CurrentUser
from app.api.docs import AUTH_ERRORS, WRITE_ERRORS, problem_responses
from app.repositories.bookings import BookingView
from app.schemas.bookings import BookingResponse, BookRequest
from app.schemas.common import Page, PageQuery
from app.services.booking_service import (
    BookingAlreadyCancelledError,
    BookingNotFoundError,
    EventSoldOutError,
    IdempotencyKeyReusedError,
    InsufficientSeatsError,
    NotBookingOwnerError,
)
from app.services.event_service import EventAlreadyStartedError, EventNotFoundError

router = APIRouter(tags=["bookings"])

IDEMPOTENCY_KEY_PATTERN = r"^[A-Za-z0-9._:-]{1,64}$"


@router.post(
    "/api/events/{event_id}/book",
    status_code=status.HTTP_201_CREATED,
    responses={
        200: {
            "description": (
                "Idempotent replay: this Idempotency-Key already produced a booking for the "
                "same request, which is returned unchanged with Idempotent-Replayed: true"
            ),
            "model": BookingResponse,
            "headers": {
                "Idempotent-Replayed": {
                    "description": "Always 'true' on a replay",
                    "schema": {"type": "string"},
                }
            },
        },
        **problem_responses(
            WRITE_ERRORS,
            EventNotFoundError,
            EventSoldOutError,
            InsufficientSeatsError,
            EventAlreadyStartedError,
            IdempotencyKeyReusedError,
        ),
    },
)
def book_tickets(
    event_id: uuid.UUID,
    payload: BookRequest,
    user: CurrentUser,
    service: BookingServiceDep,
    clock: ClockDep,
    response: Response,
    idempotency_key: Annotated[
        str | None,
        Header(
            alias="Idempotency-Key",
            pattern=IDEMPOTENCY_KEY_PATTERN,
            description="Optional. Repeat it on retries to avoid booking twice.",
        ),
    ] = None,
) -> BookingResponse:
    """Book tickets for an upcoming event at its current price.

    201 for a new booking; 200 with ``Idempotent-Replayed: true`` when the
    Idempotency-Key matches an earlier identical request.
    """
    result = service.book(user, event_id, payload.tickets, idempotency_key)
    if result.replayed:
        response.status_code = status.HTTP_200_OK
        response.headers["Idempotent-Replayed"] = "true"
    return BookingResponse.of(result.booking, clock.now())


@router.get("/api/bookings/me", responses=problem_responses(AUTH_ERRORS))
def my_bookings(
    user: CurrentUser,
    service: BookingServiceDep,
    clock: ClockDep,
    paging: PageQuery,
    view: Annotated[
        BookingView | None,
        Query(description="upcoming, past or cancelled; omit for every booking"),
    ] = None,
) -> Page[BookingResponse]:
    """The signed-in user's bookings: all of them newest first, or one view
    (upcoming soonest first, past most recent first, cancelled most recent first).
    """
    items, total = service.list_mine(user, view=view, offset=paging.offset, limit=paging.page_size)
    now = clock.now()
    return Page(
        items=[BookingResponse.of(booking, now) for booking in items],
        page=paging.page,
        page_size=paging.page_size,
        total=total,
    )


# Declared after /api/bookings/me: "me" must reach the list, not be parsed as a booking id.
@router.get(
    "/api/bookings/{booking_id}",
    responses=problem_responses(AUTH_ERRORS, NotBookingOwnerError, BookingNotFoundError),
)
def get_booking(
    booking_id: uuid.UUID, user: CurrentUser, service: BookingServiceDep, clock: ClockDep
) -> BookingResponse:
    """One of your own bookings (the digital ticket)."""
    return BookingResponse.of(service.get_mine(user, booking_id), clock.now())


@router.post(
    "/api/bookings/{booking_id}/cancel",
    responses=problem_responses(
        WRITE_ERRORS,
        NotBookingOwnerError,
        BookingNotFoundError,
        BookingAlreadyCancelledError,
        EventAlreadyStartedError,
    ),
)
def cancel_booking(
    booking_id: uuid.UUID, user: CurrentUser, service: BookingServiceDep, clock: ClockDep
) -> BookingResponse:
    """Cancel your own booking before the event starts; its seats become available again."""
    return BookingResponse.of(service.cancel(user, booking_id), clock.now())
