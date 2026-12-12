"""CSRF in a real browser: a forged form POST against the session cookie (ADR-023).

The victim signs in and books through the app's own page, exactly as the SPA will:
cookies from real Set-Cookie responses, the CSRF token read from document.cookie (by the
name GET /api/auth/cookie-names reports) and sent in X-CSRF-Token. Then the victim visits
an attacker's page that auto-submits a form POST cancelling the booking. Cancelling needs
no request body, so a plain HTML form can attempt it without any CORS preflight.

- From a sibling subdomain the browser treats the request as same-site and DOES attach the
  session cookie (SameSite=Lax does not help), so only the CSRF check stands in the way.
- From an unrelated site, SameSite=Lax keeps the cookie off the request altogether.
"""

import uuid
from collections.abc import Iterator
from typing import Any

import httpx2
import pytest
from playwright.sync_api import Browser, Page
from sqlalchemy import create_engine, text

from browser_tests.conftest import AttackPage
from tests.helpers import DEFAULT_PASSWORD, event_payload

# The app page's own request: what the SPA will do for every state-changing call.
_APP_FETCH = """async ([method, path, body]) => {
    const names = await (await fetch('/api/auth/cookie-names')).json();
    const csrf = document.cookie.split('; ')
        .find(c => c.startsWith(names.csrf_token + '='))?.split('=')[1] ?? '';
    const response = await fetch(path, {
        method,
        headers: {'Content-Type': 'application/json', 'X-CSRF-Token': csrf},
        body: body === null ? undefined : JSON.stringify(body),
    });
    const text = await response.text();  // 204 has no body
    return {status: response.status, body: text ? JSON.parse(text) : null};
}"""


def _app(page: Page, method: str, path: str, body: Any = None) -> dict[str, Any]:
    result: dict[str, Any] = page.evaluate(_APP_FETCH, [method, path, body])
    return result


@pytest.fixture
def event_id(app_url: str, database: str) -> str:
    """An upcoming event, created by an admin through the API with a Bearer token."""
    server = app_url.replace("app.lumen.test", "127.0.0.1")
    email = f"admin-{uuid.uuid4().hex[:8]}@example.com"
    with httpx2.Client(base_url=server, verify=False) as api:  # the throwaway certificate
        admin = api.post(
            "/api/auth/register",
            json={"email": email, "password": DEFAULT_PASSWORD, "full_name": "Admin"},
        ).json()
        engine = create_engine(database)
        with engine.begin() as connection:
            connection.execute(
                text("UPDATE users SET role = 'admin' WHERE email = :e"), {"e": email}
            )
        engine.dispose()
        code = f"WEB-{uuid.uuid4().hex[:8].upper()}"
        event = api.post(
            "/api/events",
            json=event_payload(code=code),
            headers={"Authorization": f"Bearer {admin['access_token']}"},
        ).json()
    event_id: str = event["id"]
    return event_id


@pytest.fixture
def victim(browser: Browser, app_url: str, event_id: str) -> Iterator[tuple[Page, str]]:
    """A signed-in victim with a confirmed booking, made through the app's own page."""
    context = browser.new_context(ignore_https_errors=True)  # the throwaway certificate
    page = context.new_page()
    page.goto(f"{app_url}/health")
    email = f"victim-{uuid.uuid4().hex[:8]}@example.com"
    registered = _app(
        page,
        "POST",
        "/api/auth/register",
        {"email": email, "password": DEFAULT_PASSWORD, "full_name": "Victim"},
    )
    assert registered["status"] == 201
    booked = _app(page, "POST", f"/api/events/{event_id}/book", {"tickets": 2})
    assert booked["status"] == 201, booked
    yield page, booked["body"]["id"]
    context.close()


def _booking_status(page: Page, app_url: str, booking_id: str) -> str:
    page.goto(f"{app_url}/health")
    found = _app(page, "GET", f"/api/bookings/{booking_id}")
    assert found["status"] == 200, found
    status: str = found["body"]["status"]
    return status


def _submit_forged_cancel(
    page: Page, attacker: AttackPage, app_url: str, booking_id: str
) -> tuple[int, dict[str, Any], dict[str, str]]:
    target = f"{app_url}/api/bookings/{booking_id}/cancel"
    with page.expect_response(lambda r: r.url == target) as caught:
        page.goto(attacker.url(target))
    response = caught.value
    return response.status, response.json(), response.request.all_headers()


def test_a_sibling_subdomain_cannot_cancel_a_booking_with_a_forged_form(
    victim: tuple[Page, str], app_url: str, sibling_attacker: AttackPage
) -> None:
    page, booking_id = victim

    status, body, sent = _submit_forged_cancel(page, sibling_attacker, app_url, booking_id)

    assert "__Host-access_token=" in sent.get("cookie", "")  # SameSite did not stop it...
    assert (status, body.get("code")) == (403, "CSRF_FAILED")  # ...the CSRF check did
    assert _booking_status(page, app_url, booking_id) == "confirmed"


def test_an_unrelated_site_does_not_even_get_the_cookie_sent(
    victim: tuple[Page, str], app_url: str, cross_site_attacker: AttackPage
) -> None:
    page, booking_id = victim

    status, body, sent = _submit_forged_cancel(page, cross_site_attacker, app_url, booking_id)

    assert "__Host-access_token=" not in sent.get("cookie", "")  # SameSite=Lax
    assert (status, body.get("code")) == (401, "NOT_AUTHENTICATED")
    assert _booking_status(page, app_url, booking_id) == "confirmed"


def test_the_apps_own_page_cancels_with_the_csrf_cookie(
    victim: tuple[Page, str], app_url: str
) -> None:
    page, booking_id = victim

    cancelled = _app(page, "POST", f"/api/bookings/{booking_id}/cancel")

    assert cancelled["status"] == 200, cancelled
    assert _booking_status(page, app_url, booking_id) == "cancelled"


def test_the_apps_own_page_signs_out_and_the_browser_drops_the_cookies(
    victim: tuple[Page, str], app_url: str
) -> None:
    page, _ = victim
    assert {c["name"] for c in page.context.cookies()} >= {
        "__Host-access_token",
        "__Host-csrf_token",
    }

    signed_out = _app(page, "POST", "/api/auth/logout")
    me = _app(page, "GET", "/api/auth/me")

    assert signed_out["status"] == 204, signed_out
    names = {c["name"] for c in page.context.cookies()}
    assert "__Host-access_token" not in names and "__Host-csrf_token" not in names
    assert (me["status"], me["body"]["code"]) == (401, "NOT_AUTHENTICATED")
