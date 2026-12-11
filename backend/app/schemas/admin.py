"""Response bodies for /api/admin."""

from decimal import Decimal

from pydantic import BaseModel

from app.repositories.stats import Summary

CENT = Decimal("0.01")


class AdminSummary(BaseModel):
    revenue: Decimal
    tickets_sold: int
    confirmed_bookings: int
    cancelled_bookings: int
    upcoming_events: int
    upcoming_capacity: int
    upcoming_seats_available: int

    @classmethod
    def of(cls, summary: Summary) -> "AdminSummary":
        return cls(
            revenue=summary.revenue.quantize(CENT),
            tickets_sold=summary.tickets_sold,
            confirmed_bookings=summary.confirmed_bookings,
            cancelled_bookings=summary.cancelled_bookings,
            upcoming_events=summary.upcoming_events,
            upcoming_capacity=summary.upcoming_capacity,
            upcoming_seats_available=summary.upcoming_seats_available,
        )
