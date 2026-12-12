"""GET /api/events/search: filters combined with AND, upcoming events only (ADR-021)."""

from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.helpers import NOW, create_event

SEARCH = "/api/events/search"


def _at(days: int) -> str:
    return (NOW + timedelta(days=days)).isoformat()


@pytest.fixture
def catalogue(client: TestClient, admin_headers: dict[str, str]) -> None:
    """Six upcoming events with distinct names, venues, categories, dates and prices."""
    for code, name, venue, category, days, price in [
        ("ROCK", "Rock Night", "NSCI Dome, Mumbai", "concert", 10, "1500.00"),
        ("ROCK-LEGENDS", "ROCK Legends Live", "Phoenix Arena, Pune", "concert", 20, "2500.00"),
        ("JAZZ", "Jazz by the Bay", "NCPA, Mumbai", "concert", 30, "800.00"),
        ("DEVCONF", "DevConf India", "BIEC, Bengaluru", "conference", 15, "0.00"),
        ("SALE", "50% Off Comedy", "Canvas Laugh Club, Mumbai", "comedy", 5, "300.00"),
        ("CLUB-500", "500 Club Standup", "Habitat, Mumbai", "comedy", 25, "450.00"),
    ]:
        create_event(
            client,
            admin_headers,
            code=code,
            name=name,
            venue=venue,
            category=category,
            starts_at=_at(days),
            ticket_price=price,
        )


def _search(client: TestClient, headers: dict[str, str], **params: Any) -> list[str]:
    response = client.get(SEARCH, params=params, headers=headers)
    assert response.status_code == 200, response.text
    return [event["code"] for event in response.json()["items"]]


def _error(client: TestClient, headers: dict[str, str], **params: Any) -> Any:
    response = client.get(SEARCH, params=params, headers=headers)
    assert response.status_code == 422, response.text
    return response.json()


def test_search_is_not_captured_by_the_event_detail_route(
    client: TestClient, customer_headers: dict[str, str]
) -> None:
    # If /{event_id} were declared first, "search" would fail to parse as a UUID (422).
    assert client.get(SEARCH, headers=customer_headers).status_code == 200


def test_search_requires_sign_in(client: TestClient) -> None:
    client.cookies.clear()  # anonymous: no Authorization header and no session cookie
    assert client.get(SEARCH).status_code == 401


def test_no_filters_returns_every_upcoming_event_soonest_first(
    client: TestClient, customer_headers: dict[str, str], catalogue: None
) -> None:
    assert _search(client, customer_headers) == [
        "SALE",
        "ROCK",
        "DEVCONF",
        "ROCK-LEGENDS",
        "CLUB-500",
        "JAZZ",
    ]


def test_name_matches_any_part_ignoring_case(
    client: TestClient, customer_headers: dict[str, str], catalogue: None
) -> None:
    assert _search(client, customer_headers, name="rock") == ["ROCK", "ROCK-LEGENDS"]


def test_venue_matches_any_part_ignoring_case(
    client: TestClient, customer_headers: dict[str, str], catalogue: None
) -> None:
    assert _search(client, customer_headers, venue="mumbai") == [
        "SALE",
        "ROCK",
        "CLUB-500",
        "JAZZ",
    ]


def test_percent_sign_in_a_search_matches_literally(
    client: TestClient, customer_headers: dict[str, str], catalogue: None
) -> None:
    # Unescaped, "50%" becomes the pattern %50%% and also matches "500 Club Standup".
    assert _search(client, customer_headers, name="50%") == ["SALE"]


def test_underscore_in_a_search_matches_literally(
    client: TestClient, customer_headers: dict[str, str], catalogue: None
) -> None:
    # Unescaped, "_" matches any single character, so "R_ck" would match "Rock Night".
    assert _search(client, customer_headers, name="R_ck") == []


def test_category_matches_exactly(
    client: TestClient, customer_headers: dict[str, str], catalogue: None
) -> None:
    assert _search(client, customer_headers, category="comedy") == ["SALE", "CLUB-500"]


def test_date_range_is_inclusive(
    client: TestClient, customer_headers: dict[str, str], catalogue: None
) -> None:
    assert _search(client, customer_headers, date_from=_at(10), date_to=_at(20)) == [
        "ROCK",
        "DEVCONF",
        "ROCK-LEGENDS",
    ]


def test_price_range_is_inclusive_and_includes_free_events(
    client: TestClient, customer_headers: dict[str, str], catalogue: None
) -> None:
    assert _search(client, customer_headers, min_price="0", max_price="450") == [
        "SALE",
        "DEVCONF",
        "CLUB-500",
    ]


def test_filters_combine_with_and(
    client: TestClient, customer_headers: dict[str, str], catalogue: None
) -> None:
    results = _search(
        client, customer_headers, category="concert", venue="mumbai", max_price="1000"
    )

    assert results == ["JAZZ"]


@pytest.mark.parametrize(
    ("sort", "expected_first"),
    [
        ("starts_at", "SALE"),
        ("-starts_at", "JAZZ"),
        ("ticket_price", "DEVCONF"),
        ("-ticket_price", "ROCK-LEGENDS"),
    ],
)
def test_results_can_be_sorted(
    client: TestClient,
    customer_headers: dict[str, str],
    catalogue: None,
    sort: str,
    expected_first: str,
) -> None:
    assert _search(client, customer_headers, sort=sort)[0] == expected_first


def test_search_excludes_deleted_events(
    client: TestClient,
    admin_headers: dict[str, str],
    customer_headers: dict[str, str],
    catalogue: None,
) -> None:
    jazz = client.get(SEARCH, params={"name": "jazz"}, headers=customer_headers).json()
    client.delete(f"/api/events/{jazz['items'][0]['id']}", headers=admin_headers)

    assert _search(client, customer_headers, name="jazz") == []


def test_search_is_paginated_and_counts_all_matches(
    client: TestClient, customer_headers: dict[str, str], catalogue: None
) -> None:
    response = client.get(
        SEARCH, params={"venue": "mumbai", "page_size": 3, "page": 2}, headers=customer_headers
    ).json()

    assert [event["code"] for event in response["items"]] == ["JAZZ"]
    assert response["total"] == 4


def test_date_range_must_be_in_order(client: TestClient, customer_headers: dict[str, str]) -> None:
    body = _error(client, customer_headers, date_from=_at(20), date_to=_at(10))

    assert body["code"] == "INVALID_DATE_RANGE"


def test_price_range_must_be_in_order(client: TestClient, customer_headers: dict[str, str]) -> None:
    body = _error(client, customer_headers, min_price="500", max_price="100")

    assert body["code"] == "INVALID_PRICE_RANGE"


@pytest.mark.parametrize(
    "params",
    [
        {"category": "cooking"},
        {"sort": "popularity"},
        {"min_price": "-1"},
        {"date_from": "2027-02-01T10:00:00"},  # no timezone: ambiguous
        {"name": "x" * 201},
    ],
)
def test_invalid_search_parameters_are_rejected(
    client: TestClient, customer_headers: dict[str, str], params: dict[str, str]
) -> None:
    assert _error(client, customer_headers, **params)["code"] == "VALIDATION_ERROR"
