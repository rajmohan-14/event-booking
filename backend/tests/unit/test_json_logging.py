"""Log lines are single-line JSON so they can be searched and filtered by field."""

import json
import logging
import sys

from app.core.logging import JsonFormatter
from app.core.request_context import request_id_var


def _record(message: str, **extra: object) -> logging.LogRecord:
    record = logging.LogRecord("app.test", logging.INFO, __file__, 1, message, None, None)
    record.__dict__.update(extra)
    return record


def test_log_line_is_json_with_standard_fields() -> None:
    line = JsonFormatter().format(_record("booking created"))

    entry = json.loads(line)
    assert entry["level"] == "INFO"
    assert entry["logger"] == "app.test"
    assert entry["message"] == "booking created"
    assert "timestamp" in entry
    assert "\n" not in line


def test_log_line_carries_the_current_request_id() -> None:
    token = request_id_var.set("req-42")
    try:
        entry = json.loads(JsonFormatter().format(_record("hello")))
    finally:
        request_id_var.reset(token)

    assert entry["request_id"] == "req-42"


def test_extra_fields_are_included() -> None:
    entry = json.loads(JsonFormatter().format(_record("done", status_code=201, duration_ms=12.5)))

    assert entry["status_code"] == 201
    assert entry["duration_ms"] == 12.5


def test_exception_traceback_is_included() -> None:
    try:
        raise ValueError("boom")
    except ValueError:
        record = logging.LogRecord(
            "app.test", logging.ERROR, __file__, 1, "failed", None, sys.exc_info()
        )

    entry = json.loads(JsonFormatter().format(record))

    assert "ValueError: boom" in entry["exception"]
