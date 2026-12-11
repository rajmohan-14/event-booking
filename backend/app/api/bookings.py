"""Booking endpoints."""

import uuid

from fastapi import APIRouter, status

from app.api.deps import BookingServiceDep, ClockDep, CurrentUser
from app.schemas.bookings import BookingResponse, BookRequest

router = APIRouter(tags=["bookings"])


@router.post("/api/events/{event_id}/book", status_code=status.HTTP_201_CREATED)
def book_tickets(
    event_id: uuid.UUID,
    payload: BookRequest,
    user: CurrentUser,
    service: BookingServiceDep,
    clock: ClockDep,
) -> BookingResponse:
    """Book tickets for an upcoming event at its current price."""
    booking = service.book(user, event_id, payload.tickets)
    return BookingResponse.of(booking, clock.now())
