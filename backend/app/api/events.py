"""Event endpoints."""

import uuid

from fastapi import APIRouter, Response, status

from app.api.deps import AdminUser, ClockDep, EventServiceDep
from app.schemas.events import EventCreate, EventResponse, EventUpdate

router = APIRouter(prefix="/api/events", tags=["events"])


@router.post("", status_code=status.HTTP_201_CREATED)
def create_event(
    payload: EventCreate, admin: AdminUser, service: EventServiceDep, clock: ClockDep
) -> EventResponse:
    """Create an event (admin only). All its seats start available."""
    event = service.create(payload.details(), seats=payload.seats_available)
    return EventResponse.of(event, clock.now())


@router.put("/{event_id}")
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


@router.delete("/{event_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_event(event_id: uuid.UUID, admin: AdminUser, service: EventServiceDep) -> Response:
    """Delete an event (admin only). It disappears from listings and cannot be booked;
    existing bookings keep their history.
    """
    service.delete(event_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
