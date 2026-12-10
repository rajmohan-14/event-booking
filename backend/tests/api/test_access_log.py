"""Every request produces exactly one access-log entry with its outcome and timing."""

import logging

import pytest
from fastapi.testclient import TestClient


def _access_records(caplog: pytest.LogCaptureFixture) -> list[logging.LogRecord]:
    return [record for record in caplog.records if record.name == "app.access"]


def test_successful_request_is_logged(client: TestClient, caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.INFO, logger="app.access"):
        response = client.get("/health", headers={"X-Request-ID": "log-test-1"})

    [record] = _access_records(caplog)
    assert record.__dict__["method"] == "GET"
    assert record.__dict__["path"] == "/health"
    assert record.__dict__["status_code"] == 200
    assert record.__dict__["duration_ms"] >= 0
    assert record.__dict__["request_id"] == response.headers["x-request-id"] == "log-test-1"


def test_failed_request_is_logged_with_its_status(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.INFO, logger="app.access"):
        client.get("/api/does-not-exist")

    [record] = _access_records(caplog)
    assert record.__dict__["status_code"] == 404
