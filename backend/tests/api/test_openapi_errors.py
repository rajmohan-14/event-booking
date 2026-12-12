"""The OpenAPI document describes the error responses the API really returns.

EXPECTED lists, per operation, the error statuses and codes that the API tests prove that
operation returns. The generated document must match it exactly: nothing missing, nothing
added for show. (A 500 is possible anywhere and is described once in the API description,
not repeated on every operation.)

Every documented error uses the real body: RFC 9457 problem details served as
application/problem+json - not FastAPI's default HTTPValidationError, which this API never
returns.
"""

from typing import Any

import pytest
from fastapi import FastAPI

AUTH = {401: {"NOT_AUTHENTICATED", "INVALID_TOKEN"}}
ADMIN = {**AUTH, 403: {"ADMIN_REQUIRED"}}
# State-changing requests made with the session cookie also need a valid CSRF token (ADR-023).
WRITE = {**AUTH, 403: {"CSRF_FAILED"}}
ADMIN_WRITE = {**AUTH, 403: {"ADMIN_REQUIRED", "CSRF_FAILED"}}
VALIDATION = {"VALIDATION_ERROR"}

EXPECTED: dict[tuple[str, str], dict[int, set[str]]] = {
    ("post", "/api/auth/register"): {
        403: {"CSRF_FAILED"},  # a foreign Origin (login CSRF)
        409: {"EMAIL_ALREADY_REGISTERED"},
        422: VALIDATION | {"EMAIL_DOMAIN_RESERVED"},
    },
    ("post", "/api/auth/login"): {
        401: {"INVALID_CREDENTIALS"},
        403: {"CSRF_FAILED"},
        422: VALIDATION,
    },
    ("get", "/api/auth/me"): AUTH,
    ("post", "/api/auth/logout"): WRITE,
    ("get", "/api/auth/cookie-names"): {},  # public, no input: nothing to fail
    ("get", "/api/events"): {**AUTH, 422: VALIDATION},
    ("get", "/api/events/search"): {
        **AUTH,
        422: VALIDATION | {"INVALID_DATE_RANGE", "INVALID_PRICE_RANGE"},
    },
    ("get", "/api/events/{event_id}"): {**AUTH, 404: {"EVENT_NOT_FOUND"}, 422: VALIDATION},
    ("post", "/api/events"): {
        **ADMIN_WRITE,
        409: {"EVENT_CODE_TAKEN"},
        422: VALIDATION | {"EVENT_START_IN_PAST", "EVENT_CODE_RESERVED"},
    },
    ("put", "/api/events/{event_id}"): {
        **ADMIN_WRITE,
        404: {"EVENT_NOT_FOUND"},
        409: {"EVENT_CODE_TAKEN", "EVENT_ALREADY_STARTED"},
        422: VALIDATION | {"EVENT_START_IN_PAST", "EVENT_CODE_RESERVED"},
    },
    ("delete", "/api/events/{event_id}"): {
        **ADMIN_WRITE,
        404: {"EVENT_NOT_FOUND"},
        422: VALIDATION,
    },
    ("post", "/api/events/{event_id}/add-seats"): {
        **ADMIN_WRITE,
        404: {"EVENT_NOT_FOUND"},
        409: {"EVENT_ALREADY_STARTED"},
        422: VALIDATION,
    },
    ("post", "/api/events/{event_id}/book"): {
        **WRITE,
        404: {"EVENT_NOT_FOUND"},
        409: {"EVENT_SOLD_OUT", "INSUFFICIENT_SEATS", "EVENT_ALREADY_STARTED"},
        422: VALIDATION | {"IDEMPOTENCY_KEY_REUSED"},
    },
    ("get", "/api/bookings/me"): {**AUTH, 422: VALIDATION},
    ("get", "/api/bookings/{booking_id}"): {
        **AUTH,
        403: {"NOT_BOOKING_OWNER"},
        404: {"BOOKING_NOT_FOUND"},
        422: VALIDATION,
    },
    ("post", "/api/bookings/{booking_id}/cancel"): {
        **AUTH,
        403: {"NOT_BOOKING_OWNER", "CSRF_FAILED"},
        404: {"BOOKING_NOT_FOUND"},
        409: {"BOOKING_ALREADY_CANCELLED", "EVENT_ALREADY_STARTED"},
        422: VALIDATION,
    },
    ("get", "/api/admin/events"): {**ADMIN, 422: VALIDATION},
    ("get", "/api/admin/summary"): ADMIN,
}


@pytest.fixture(scope="module")
def spec(settings: Any) -> dict[str, Any]:
    from app.main import create_app

    app: FastAPI = create_app(settings)
    document: dict[str, Any] = app.openapi()
    return document


def _errors(operation: dict[str, Any]) -> dict[int, dict[str, Any]]:
    return {
        int(status): response
        for status, response in operation["responses"].items()
        if int(status) >= 400
    }


def test_every_api_operation_is_covered_by_this_test(spec: dict[str, Any]) -> None:
    documented = {
        (method, path)
        for path, operations in spec["paths"].items()
        if path.startswith("/api/")
        for method in operations
    }

    assert documented == set(EXPECTED)


@pytest.mark.parametrize(("method", "path"), sorted(EXPECTED))
def test_documented_error_statuses_match_reality(
    spec: dict[str, Any], method: str, path: str
) -> None:
    errors = _errors(spec["paths"][path][method])

    assert set(errors) == set(EXPECTED[(method, path)])


@pytest.mark.parametrize(
    ("method", "path"), sorted(op for op, errors in EXPECTED.items() if errors)
)
def test_each_error_names_its_codes_and_uses_problem_details(
    spec: dict[str, Any], method: str, path: str
) -> None:
    errors = _errors(spec["paths"][path][method])
    assert errors, "no error responses documented"  # never pass by checking nothing
    for status, response in errors.items():
        assert set(response["content"]) == {"application/problem+json"}, (path, status)
        schema = response["content"]["application/problem+json"]["schema"]
        assert schema == {"$ref": "#/components/schemas/ProblemDetails"}, (path, status)
        for code in EXPECTED[(method, path)][status]:
            assert code in response["description"], (path, status, code)


def test_problem_details_schema_matches_the_real_error_body(spec: dict[str, Any]) -> None:
    schema = spec["components"]["schemas"]["ProblemDetails"]

    assert set(schema["properties"]) == {
        "type",
        "title",
        "status",
        "detail",
        "code",
        "request_id",
        "errors",
    }
    assert set(schema["required"]) == {"type", "title", "status", "detail", "code", "request_id"}


def test_fastapis_default_validation_schema_is_not_advertised(spec: dict[str, Any]) -> None:
    assert "HTTPValidationError" not in spec["components"]["schemas"]


def test_readiness_documents_its_503(spec: dict[str, Any]) -> None:
    assert "503" in spec["paths"]["/health/ready"]["get"]["responses"]


def test_booking_documents_its_idempotent_replay(spec: dict[str, Any]) -> None:
    # A repeated request with the same Idempotency-Key answers 200 with the original booking
    # (tests/api/test_booking_idempotency.py) - a real response, so it is documented too.
    responses = spec["paths"]["/api/events/{event_id}/book"]["post"]["responses"]

    assert "Idempotent-Replayed" in responses["200"]["description"]
    assert responses["200"]["content"]["application/json"]["schema"] == {
        "$ref": "#/components/schemas/BookingResponse"
    }
    assert "Idempotent-Replayed" in responses["200"]["headers"]
