"""OpenAPI error responses, built from the error classes the services actually raise.

Each route lists the AppError subclasses it can produce; their status and code come from
the classes themselves, so renaming a code can never leave stale documentation behind.
tests/api/test_openapi_errors.py checks the result against what the API tests prove.
"""

from collections.abc import Iterable
from http import HTTPStatus
from typing import Any

from pydantic import BaseModel

from app.api.csrf_protection import CsrfFailedError
from app.api.deps import AdminRequiredError, NotAuthenticatedError
from app.core.errors import AppError
from app.core.tokens import InvalidTokenError

VALIDATION_ERROR_CODE = "VALIDATION_ERROR"
PROBLEM_SCHEMA_REF = {"$ref": "#/components/schemas/ProblemDetails"}

AUTH_ERRORS: tuple[type[AppError], ...] = (NotAuthenticatedError, InvalidTokenError)
ADMIN_ERRORS: tuple[type[AppError], ...] = (*AUTH_ERRORS, AdminRequiredError)
# State-changing requests: a cookie-authenticated one also needs a valid CSRF token.
WRITE_ERRORS: tuple[type[AppError], ...] = (*AUTH_ERRORS, CsrfFailedError)
ADMIN_WRITE_ERRORS: tuple[type[AppError], ...] = (*ADMIN_ERRORS, CsrfFailedError)


class ValidationIssue(BaseModel):
    loc: list[str | int]
    msg: str
    type: str


class ProblemDetails(BaseModel):
    """The body of every error response (RFC 9457), served as application/problem+json."""

    type: str
    title: str
    status: int
    detail: str
    code: str
    request_id: str
    errors: list[ValidationIssue] | None = None  # only on VALIDATION_ERROR


def problem_responses(
    *errors: type[AppError] | Iterable[type[AppError]], validation: bool = True
) -> dict[int | str, dict[str, Any]]:
    """``responses=`` for a route: one entry per status, naming every code it can carry.

    ``validation`` adds the 422 VALIDATION_ERROR that FastAPI raises for any route with
    parameters or a body.
    """
    codes_by_status: dict[int, list[str]] = {}
    if validation:
        codes_by_status[HTTPStatus.UNPROCESSABLE_ENTITY] = [VALIDATION_ERROR_CODE]
    for item in errors:
        group = [item] if isinstance(item, type) else list(item)
        for error in group:
            codes = codes_by_status.setdefault(int(error.status_code), [])
            if error.code not in codes:
                codes.append(error.code)

    return {
        status: {
            "description": f"{HTTPStatus(status).phrase}: {', '.join(codes)}",
            "content": {"application/problem+json": {"schema": PROBLEM_SCHEMA_REF}},
        }
        for status, codes in sorted(codes_by_status.items())
    }
