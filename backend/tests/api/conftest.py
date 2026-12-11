"""Fixtures for API tests.

API tests run on a fixed clock: "now" is NOW unless a test moves it. Time rules (token
expiry, "an event that has started cannot be booked") are then exact and never depend on
when the suite happens to run.
"""

from datetime import UTC, datetime

import pytest
from fastapi import FastAPI

from app.core.clock import FixedClock
from app.core.config import Settings
from app.main import create_app

NOW = datetime(2027, 1, 1, 12, 0, tzinfo=UTC)


@pytest.fixture
def clock() -> FixedClock:
    return FixedClock(NOW)


@pytest.fixture
def app(settings: Settings, clock: FixedClock) -> FastAPI:
    return create_app(settings, clock=clock)
