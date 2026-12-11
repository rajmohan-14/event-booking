"""Booking endpoints."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Header, Response, status

from app.api.deps import BookingServiceDep, ClockDep, CurrentUser
from app.schemas.bookings import BookingResponse, BookRequest

router = APIRouter(tags=["bookings"])

IDEMPOTENCY_KEY_PATTERN = r"^[A-Za-z0-9._:-]{1,64}$"


@router.post("/api/events/{event_id}/book", status_code=status.HTTP_201_CREATED)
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
