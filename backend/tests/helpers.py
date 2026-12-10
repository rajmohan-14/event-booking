"""Small helpers shared by API tests."""

from typing import Any

from fastapi.testclient import TestClient

DEFAULT_PASSWORD = "correct horse battery"


def register(
    client: TestClient,
    email: str = "raj@example.com",
    password: str = DEFAULT_PASSWORD,
    full_name: str = "Raj Mohan",
) -> dict[str, Any]:
    """Register through the API and return the AuthResponse body."""
    response = client.post(
        "/api/auth/register",
        json={"email": email, "password": password, "full_name": full_name},
    )
    assert response.status_code == 201, response.text
    body: dict[str, Any] = response.json()
    return body


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}
