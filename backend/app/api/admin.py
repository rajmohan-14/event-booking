"""Admin-only views."""

from fastapi import APIRouter

from app.api.deps import AdminUser, ClockDep, EventServiceDep
from app.schemas.admin import AdminSummary
from app.schemas.common import Page, PageQuery
from app.schemas.events import EventWithSales

router = APIRouter(prefix="/api/admin", tags=["admin"])


@router.get("/events")
def events_with_sales(
    admin: AdminUser, service: EventServiceDep, clock: ClockDep, paging: PageQuery
) -> Page[EventWithSales]:
    """Every event, including past and deleted ones, with seats sold and revenue from
    confirmed bookings. Latest-starting first.
    """
    items, total = service.list_with_sales(offset=paging.offset, limit=paging.page_size)
    now = clock.now()
    return Page(
        items=[EventWithSales.of_sales(sales, now) for sales in items],
        page=paging.page,
        page_size=paging.page_size,
        total=total,
    )


@router.get("/summary")
def summary(admin: AdminUser, service: EventServiceDep) -> AdminSummary:
    """Headline figures across every event: revenue and tickets from confirmed bookings
    (deleted events included), booking counts, and the capacity of live upcoming events.
    """
    return AdminSummary.of(service.summary())
