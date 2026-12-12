"""The API serves the built React app from the same origin when FRONTEND_DIST is set.

One origin keeps the browser session exactly as designed (ADR-023): the HttpOnly __Host-
cookies, SameSite=Lax, and the CSRF and Origin checks need no cross-site exceptions. API
routes always win over the app, and an unknown /api path is still a problem-details 404.
"""

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.engine import Engine

from app.core.config import Settings
from app.main import create_app

INDEX = '<!doctype html><html><body><div id="root">LUMEN-INDEX</div></body></html>'
SCRIPT = "console.log('lumen app')"


@pytest.fixture
def dist(tmp_path: Path) -> Path:
    """A stand-in for frontend/dist: index.html, a hashed asset and a root file."""
    build = tmp_path / "dist"
    (build / "assets").mkdir(parents=True)
    (build / "index.html").write_text(INDEX)
    (build / "assets" / "index-AbC123.js").write_text(SCRIPT)
    (build / "favicon.svg").write_text("<svg xmlns='http://www.w3.org/2000/svg'/>")
    # A file next to the build, which must never be reachable through it.
    (tmp_path / "secret.txt").write_text("TOP-SECRET")
    return build


@pytest.fixture
def spa(settings: Settings, dist: Path, clean_db: Engine) -> Iterator[TestClient]:
    app = create_app(settings.model_copy(update={"frontend_dist": dist}))
    with TestClient(app, base_url="https://testserver") as client:
        yield client


def _is_index(response_text: str) -> bool:
    return "LUMEN-INDEX" in response_text


def test_root_serves_the_app(spa: TestClient) -> None:
    response = spa.get("/")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert _is_index(response.text)


def test_index_is_revalidated_so_a_new_deploy_is_picked_up(spa: TestClient) -> None:
    # The hashed assets change on every build; a cached index.html would point at old ones.
    assert spa.get("/").headers["cache-control"] == "no-cache"
    assert spa.get("/events").headers["cache-control"] == "no-cache"


@pytest.mark.parametrize(
    "path", ["/events", "/events/7b0b6a5e-1d55-4bd3-9b7e-8a0b3c9a2f10", "/bookings?view=past"]
)
def test_app_routes_serve_index_so_refresh_and_direct_links_work(
    spa: TestClient, path: str
) -> None:
    response = spa.get(path)
    assert response.status_code == 200
    assert _is_index(response.text)


def test_built_assets_are_served_as_files(spa: TestClient) -> None:
    response = spa.get("/assets/index-AbC123.js")
    assert response.status_code == 200
    assert response.text == SCRIPT
    assert "javascript" in response.headers["content-type"]


def test_files_in_the_build_root_are_served(spa: TestClient) -> None:
    response = spa.get("/favicon.svg")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("image/svg+xml")


def test_a_missing_asset_is_a_404_not_the_app(spa: TestClient) -> None:
    # Serving index.html for a missing .js file would hide a broken build behind a blank page.
    response = spa.get("/assets/missing-XyZ.js")
    assert response.status_code == 404


@pytest.mark.parametrize("path", ["/api", "/api/", "/api/unknown", "/api/events/x/unknown"])
def test_unknown_api_paths_stay_problem_details_404s(spa: TestClient, path: str) -> None:
    response = spa.get(path)
    assert response.status_code == 404
    assert response.headers["content-type"] == "application/problem+json"
    assert response.json()["code"] == "NOT_FOUND"


def test_api_routes_take_precedence_over_the_app(spa: TestClient) -> None:
    response = spa.get("/api/auth/cookie-names")
    assert response.status_code == 200
    assert response.json() == {
        "access_token": "__Host-access_token",
        "csrf_token": "__Host-csrf_token",
    }


@pytest.mark.parametrize("path", ["/health", "/health/ready", "/openapi.json"])
def test_health_and_api_docs_are_unchanged(spa: TestClient, path: str) -> None:
    response = spa.get(path)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/json")


def test_interactive_api_docs_are_not_replaced_by_the_app(spa: TestClient) -> None:
    response = spa.get("/docs")
    assert response.status_code == 200
    assert "swagger" in response.text.lower()
    assert not _is_index(response.text)


def test_the_app_route_is_not_part_of_the_api_document(spa: TestClient) -> None:
    paths = spa.get("/openapi.json").json()["paths"]
    assert all(path.startswith(("/api", "/health")) for path in paths)


@pytest.mark.parametrize(
    "path",
    ["/../secret.txt", "/%2e%2e/secret.txt", "/assets/..%2f..%2fsecret.txt", "/..%2fsecret.txt"],
)
def test_files_outside_the_build_are_never_served(spa: TestClient, path: str) -> None:
    response = spa.get(path)
    assert "TOP-SECRET" not in response.text


@pytest.mark.parametrize("method", ["post", "put", "delete"])
def test_writes_to_app_paths_do_not_return_the_app(spa: TestClient, method: str) -> None:
    response = spa.request(method.upper(), "/events")
    assert response.status_code in (404, 405)
    assert not _is_index(response.text)


def test_without_frontend_dist_the_api_serves_no_app(client: TestClient) -> None:
    """Local development: Vite serves the app, and the API stays API-only."""
    response = client.get("/")
    assert response.status_code == 404
    assert response.json()["code"] == "NOT_FOUND"
