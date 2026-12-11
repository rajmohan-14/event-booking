"""Event endpoints."""

from fastapi import APIRouter, status

from app.api.deps import AdminUser, ClockDep, EventServiceDep
from app.schemas.events import EventCreate, EventResponse

router = APIRouter(prefix="/api/events", tags=["events"])


@router.post("", status_code=status.HTTP_201_CREATED)
def create_event(
    payload: EventCreate, admin: AdminUser, service: EventServiceDep, clock: ClockDep
) -> EventResponse:
    """Create an event (admin only). All its seats start available."""
    event = service.create(payload.details(), seats=payload.seats_available)
    return EventResponse.of(event, clock.now())
