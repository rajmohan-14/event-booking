"""Origin check for signing in and registering: no login CSRF (ADR-023).

These requests have no session yet, so there is no CSRF token to check; the CSRF check on
authenticated writes (app.api.csrf_protection) does not apply. The risk is login CSRF: a
foreign page signs the victim's browser in to the attacker's account.

Policy: browsers always send an Origin header with a POST. If it is present and not one of
ours (app.api.origins), refuse with 403 CSRF_FAILED before the credentials are looked at.
If it is absent, the client is not a browser (curl, a mobile app, a server), so allow it.
"""

import logging

from fastapi import Request

from app.api.csrf_protection import CsrfFailedError
from app.api.deps import SettingsDep
from app.api.origins import is_allowed_origin

logger = logging.getLogger(__name__)


def require_allowed_origin(request: Request, settings: SettingsDep) -> None:
    origin = request.headers.get("origin")
    if origin is not None and not is_allowed_origin(origin, request, settings):
        logger.warning(
            "Origin check failed for sign-in: the Origin is not allowed",
            extra={"method": request.method, "path": request.url.path},
        )
        raise CsrfFailedError()
